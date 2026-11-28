/*
 * =============================================================================
 * HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA
 * Firmware Didático de Bancada HIL Sem Motores/Sensores Físicos (ESP32)
 * Arquivo: poc_etapa2_bancada/esp32_rov_bancada_hil/esp32_rov_bancada_hil.ino
 * =============================================================================
 *
 * VISÃO GERAL — COMO FUNCIONA O FLUXO COMPLETO NA BANCADA:
 *
 *   [PC / Cockpit HTML] ──(Wi-Fi / Celular)──> [Raspberry Pi 4] ──(USB)──> [ESP32]
 *          ▲                                                                   │
 *          └────────────(Tempo de Ida e Volta calculado no PC)─────────────────┘
 *
 * COMO NÃO HÁ MOTORES NEM SENSORES FÍSICOS PLUGADOS, O ESP32 FAZ 4 TAREFAS:
 *   1. RECEBE comandos vindos pela USB Serial (ex.: botão CIMA / BAIXO / PARAR)
 *      ou digitados direto no Monitor Serial da Arduino IDE (115200 bps).
 *   2. VALIDA segurança e sequência (Anti-Replay por número `SEQ`):
 *      - Descarta pacotes repetidos ou fora de ordem (`SEQ <= ultimoSeqAceito`).
 *      - Executa a Máquina de Estados de Proteção (Tabela 5 do Relatório Final):
 *          Estado 0: Operação Remota Normal (OCC Macaé no controle)
 *          Estado 1: Degradação / Vídeo congelado (trava avanço, mantém profundidade)
 *          Estado 2: Failsafe Rota 8 em 1,50 s sem sinal (revoga OCC + recuo seguro)
 *          Estado 3: Contingência prolongada (>= 15 s) ou corte de umbilical
 *          Estado 4: Link voltou estável por 3,0 s -> AGUARDA confirmação `CONFIRM_RESUME`
 *   3. SIMULA OS MOTORES E SENSORES FICTÍCIOS a 50 Hz (a cada 20 ms):
 *      - Calcula os valores PWM virtuais (1100 a 1900 us, neutro em 1500 us) e uma
 *        descrição clara da ação (ex.: "AVANCANDO (+45%)").
 *      - Atualiza sensores fictícios coerentes com o movimento: profundidade (m),
 *        rumo/bússola (graus), inclinação pitch (graus), temperatura da água (°C),
 *        corrente elétrica (A) e tensão da bateria (V).
 *      - Pisca o LED azul onboard da placa (GPIO 2) para dar feedback visual.
 *   4. COSPE A RESPOSTA EM JSON PELA SERIAL PARA A RASPBERRY PI:
 *      - Devolve o mesmo `seq_echo` enviado pelo computador (permitindo calcular o
 *        tempo exato de Ida e Volta), o tempo interno de processamento (`esp_proc_us`),
 *        a saída dos motores e todas as leituras fictícias dos sensores.
 * =============================================================================
 */

#include <Arduino.h>

// =============================================================================
// BLOCO 1 — CONFIGURAÇÕES BÁSICAS E TEMPOS OFICIAIS DE SEGURANÇA (TABELA 5)
// =============================================================================
const int           PIN_LED_PLACA          = 2;       // LED azul embutido no ESP32
const unsigned long BAUD_SERIAL            = 115200;  // Velocidade da porta USB
const unsigned long CICLO_CONTROLE_MS      = 20;      // 50 Hz (atualiza simulação a cada 20 ms)
const unsigned long INTERVALO_TELEMETRIA_MS = 100;    // 10 Hz (cospe JSON contínuo a cada 100 ms)

// Limiares da Tabela 5 (p. 23 do Relatório Final):
const unsigned long SLA_RTT_MAX_MS         = 250;     // Acima de 250 ms entra em Degradação
const unsigned long TIMEOUT_DEGRADACAO_MS  = 500;     // 0,50 s sem sinal -> Estado 1
const unsigned long TIMEOUT_WATCHDOG_MS    = 1500;    // 1,50 s sem sinal -> Estado 2 (Rota 8)
const unsigned long DURACAO_RECUO_SEG_MS   = 4500;    // 4,50 s recuando no Failsafe antes de pairar
const unsigned long TIMEOUT_LOCAL_MS       = 15000;   // 15,0 s sem sinal -> Estado 3 (Local)
const unsigned long TEMPO_LINK_ESTAVEL_MS  = 3000;    // 3,00 s íntegro para liberar Estado 4

// =============================================================================
// BLOCO 2 — ESTADOS DA MÁQUINA DE PROTEÇÃO (FSM) E ESTRUTURAS DE DADOS
// =============================================================================
enum EstadoProtecao {
  ESTADO_0_NOMINAL_OCC     = 0,  // Tudo normal: obedece comandos do OCC Macaé
  ESTADO_1_DEGRADACAO      = 1,  // Sinal ruim ou vídeo travado: zera avanço e paira
  ESTADO_2_FAILSAFE_ROTA8  = 2,  // Venceu 1,50 s: revoga OCC, recua curto e paira
  ESTADO_3_AUTONOMO_LOCAL  = 3,  // Sem sinal >= 15 s ou umbilical cortado
  ESTADO_4_AGUARDA_OPERADOR = 4  // Link voltou, mas só move após CONFIRM_RESUME humano
};

struct ComandoRemoto {
  long  seq;
  float surge;              // Avanço / Ré (-100% a +100%)
  float sway;               // Lateral (-100% a +100%)
  float heave;              // Vertical Subir/Descer (-100% a +100%)
  float yaw;                // Giro Esquerda/Direita (-100% a +100%)
  char  botao[24];          // Nome amigável do botão apertado (ex.: "CIMA", "PARAR")
};

struct SensoresFicticios {
  float profundidade_m;     // Profundidade simulada em metros (aumenta ao descer)
  float sp_profundidade_m;  // Profundidade-alvo congelada no modo Hover/Failsafe
  float rumo_graus;         // Bússola virtual de 0.0° a 359.9°
  float pitch_graus;        // Inclinação longitudinal ao acelerar/frear
  float temp_agua_c;        // Temperatura simulada da água (varia suavemente)
  float bateria_v;          // Tensão da bateria virtual (cai um pouco sob carga)
  float corrente_a;         // Corrente consumida pelos motores simulados (A)
};

struct MotoresVirtuais {
  int  pwm_esq_us;          // 1500 = parado | >1500 = frente | <1500 = ré
  int  pwm_dir_us;
  int  pwm_vert_us;
  char output_acao[64];     // Texto claro devolvido para a interface (ex.: "AVANCANDO")
};

// =============================================================================
// BLOCO 3 — VARIÁVEIS GLOBAIS DO SISTEMA
// =============================================================================
EstadoProtecao   estadoAtual = ESTADO_0_NOMINAL_OCC;
ComandoRemoto    cmdAtivo    = {0, 0.0f, 0.0f, 0.0f, 0.0f, "NENHUM"};

SensoresFicticios sensores = {
  18.50f,  // profundidade_m inicial
  18.50f,  // sp_profundidade_m inicial
  142.0f,  // rumo_graus inicial
  0.0f,    // pitch_graus
  16.4f,   // temp_agua_c
  15.2f,   // bateria_v
  1.8f     // corrente_a em repouso
};

MotoresVirtuais motores = {1500, 1500, 1500, "PAIRANDO (NEUTRO)"};

unsigned long ultimoSinalValidoMs      = 0;
unsigned long inicioLinkEstavelMs      = 0;
unsigned long inicioRecuoFailsafeMs    = 0;
unsigned long rttWanInformadoMs        = 60;
unsigned long idadeVideoInformadaMs    = 70;

long          ultimoSeqAceito          = 0;
unsigned long pacotesDescartadosSeq    = 0;
bool          autoridadeRevogada       = false;
bool          videoCongelado           = false;
bool          corteUmbilicalSimulado   = false;
bool          recuoConcluido           = false;

// true = útil quando plugado sozinho no Monitor Serial; false = controlado pelo RPi
bool          autoHeartbeatInterno     = true;

// =============================================================================
// BLOCO 4 — FUNÇÕES AUXILIARES (TEXTO DO ESTADO, PWM E SIMULADOR VIRTUAL)
// =============================================================================
const char* nomeDoEstado(EstadoProtecao st) {
  switch (st) {
    case ESTADO_0_NOMINAL_OCC:      return "OCC_MACAE_NOMINAL";
    case ESTADO_1_DEGRADACAO:       return "DEGRADACAO_HOVER";
    case ESTADO_2_FAILSAFE_ROTA8:   return "FAILSAFE_ROTA8_RECUO";
    case ESTADO_3_AUTONOMO_LOCAL:   return "ESP32_AUTONOMO_LOCAL";
    case ESTADO_4_AGUARDA_OPERADOR: return "AGUARDANDO_CONFIRMACAO";
    default:                        return "DESCONHECIDO";
  }
}

int percentualParaPwm(float pct) {
  pct = constrain(pct, -100.0f, 100.0f);
  return 1500 + (int)(pct * 4.0f); // -100% -> 1100 us | 0% -> 1500 us | +100% -> 1900 us
}

void simularMotoresESensores(float dt_s, float surgeCmd, float yawCmd, float heaveCmd) {
  // 1. Calcula o PWM fictício de cada propulsor
  float outEsq  = constrain(surgeCmd + yawCmd, -100.0f, 100.0f);
  float outDir  = constrain(surgeCmd - yawCmd, -100.0f, 100.0f);
  float outVert = constrain(heaveCmd, -100.0f, 100.0f);

  motores.pwm_esq_us  = percentualParaPwm(outEsq);
  motores.pwm_dir_us  = percentualParaPwm(outDir);
  motores.pwm_vert_us = percentualParaPwm(outVert);

  // 2. Define uma frase clara explicando o que o ESP32 decidiu fazer nos motores
  if (estadoAtual == ESTADO_2_FAILSAFE_ROTA8) {
    if (!recuoConcluido) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "FAILSAFE ROTA 8: RECUO SEGURO (-35%%)");
    } else {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "FAILSAFE ROTA 8: HOVER TRAVADO");
    }
  } else if (estadoAtual == ESTADO_3_AUTONOMO_LOCAL) {
    snprintf(motores.output_acao, sizeof(motores.output_acao), "CONTINGENCIA AUTONOMA NO ESP32 (NEUTRO)");
  } else if (estadoAtual == ESTADO_4_AGUARDA_OPERADOR) {
    snprintf(motores.output_acao, sizeof(motores.output_acao), "LINK OK - TRAVADO ATE CONFIRMACAO HUMANA");
  } else if (estadoAtual == ESTADO_1_DEGRADACAO) {
    snprintf(motores.output_acao, sizeof(motores.output_acao), "DEGRADADO: AVANCO BLOQUEADO (HOVER)");
  } else {
    // Operação normal (Estado 0) — descreve o movimento conforme o botão ativo
    if (abs(surgeCmd) < 1.0f && abs(yawCmd) < 1.0f && abs(heaveCmd) < 1.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "PARADO EM PAIRAGEM (NEUTRO 1500us)");
    } else if (surgeCmd > 5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "AVANCANDO PARA FRENTE (+%.0f%%)", surgeCmd);
    } else if (surgeCmd < -5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "RECUANDO PARA TRAS (%.0f%%)", surgeCmd);
    } else if (yawCmd > 5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "GIRANDO PARA DIREITA (+%.0f%%)", yawCmd);
    } else if (yawCmd < -5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "GIRANDO PARA ESQUERDA (%.0f%%)", yawCmd);
    } else if (heaveCmd < -5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "SUBINDO A SUPERFICIE (HEAVE %.0f%%)", heaveCmd);
    } else if (heaveCmd > 5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "MERGULHANDO (+%.0f%%)", heaveCmd);
    } else {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "MANOBRA COMBINADA ATIVA");
    }
  }

  // 3. Atualiza sensores fictícios como se o ROV estivesse debaixo d'água
  float ondaSuave = 0.015f * sin(millis() / 1300.0f);
  float flutuacao = (estadoAtual == ESTADO_0_NOMINAL_OCC) ? 0.0f : (sensores.sp_profundidade_m - sensores.profundidade_m) * 0.45f;

  // Ao comandar heave positivo mergulha (+profundidade); negativo sobe (-profundidade)
  sensores.profundidade_m += (heaveCmd * 0.025f + flutuacao + ondaSuave) * dt_s;
  if (sensores.profundidade_m < 0.0f)  sensores.profundidade_m = 0.0f;
  if (sensores.profundidade_m > 300.0f) sensores.profundidade_m = 300.0f;

  // Se estiver no Estado 0 em modo manual, atualiza o setpoint de profundidade junto
  if (estadoAtual == ESTADO_0_NOMINAL_OCC) {
    sensores.sp_profundidade_m = sensores.profundidade_m;
  }

  // Rumo (bússola 0 a 360 graus) responde ao comando de giro (Yaw) + leve correnteza
  float correnteMar = 0.25f * cos(millis() / 1700.0f);
  sensores.rumo_graus += (yawCmd * 0.85f + correnteMar) * dt_s;
  while (sensores.rumo_graus >= 360.0f) sensores.rumo_graus -= 360.0f;
  while (sensores.rumo_graus < 0.0f)    sensores.rumo_graus += 360.0f;

  // Pitch reage suavemente à aceleração/frenagem longitudinal
  float pitchAlvo = -surgeCmd * 0.08f + 0.3f * sin(millis() / 1100.0f);
  sensores.pitch_graus += (pitchAlvo - sensores.pitch_graus) * min(1.0f, dt_s * 6.0f);

  // Temperatura da água cai ligeiramente conforme desce (termoclina fictícia)
  sensores.temp_agua_c = constrain(18.0f - (sensores.profundidade_m * 0.04f) + 0.1f * sin(millis() / 4000.0f), 4.0f, 28.0f);

  // Corrente elétrica e tensão da bateria reagem proporcionalmente à força nos motores
  float cargaTotalPct = (abs(outEsq) + abs(outDir) + abs(outVert)) / 3.0f;
  sensores.corrente_a = 1.8f + (cargaTotalPct * 0.18f);           // 1,8 A parado até ~20 A máximo
  sensores.bateria_v  = 15.3f - (sensores.corrente_a * 0.03f);    // Queda sob carga fictícia
}

void enviarTelemetriaJson(const char* tipoMsg, long seqEcho, unsigned long espProcUs) {
  unsigned long tempoSemSinalMs = millis() - ultimoSinalValidoMs;
  Serial.printf(
    "{\"tipo\":\"%s\",\"seq_echo\":%ld,\"esp_proc_us\":%lu,\"botao\":\"%s\","
    "\"output_acao\":\"%s\",\"estado\":%d,\"estado_nome\":\"%s\","
    "\"auth_revoked\":%s,\"pwm\":[%d,%d,%d],\"depth_m\":%.2f,\"sp_depth_m\":%.2f,"
    "\"heading_deg\":%.1f,\"pitch_deg\":%.1f,\"temp_agua_c\":%.1f,"
    "\"bateria_v\":%.2f,\"corrente_a\":%.1f,\"cmd_age_ms\":%lu,"
    "\"seq_drop\":%lu,\"hb_mode\":\"%s\"}\n",
    tipoMsg,
    seqEcho,
    espProcUs,
    cmdAtivo.botao,
    motores.output_acao,
    (int)estadoAtual,
    nomeDoEstado(estadoAtual),
    autoridadeRevogada ? "true" : "false",
    motores.pwm_esq_us,
    motores.pwm_dir_us,
    motores.pwm_vert_us,
    sensores.profundidade_m,
    sensores.sp_profundidade_m,
    sensores.rumo_graus,
    sensores.pitch_graus,
    sensores.temp_agua_c,
    sensores.bateria_v,
    sensores.corrente_a,
    tempoSemSinalMs,
    pacotesDescartadosSeq,
    autoHeartbeatInterno ? "AUTO_INTERNO" : "REAL_EXTERNO"
  );
}

// =============================================================================
// BLOCO 5 — MÁQUINA DE ESTADOS DE PROTEÇÃO (5 ESTÁGIOS DA TABELA 5)
// =============================================================================
unsigned long deltaMsSeguro(unsigned long agoraMs, unsigned long refMs) {
  return (agoraMs >= refMs) ? (agoraMs - refMs) : 0UL;
}

void atualizarMaquinaEstados(unsigned long agoraMs) {
  unsigned long semSinalMs = deltaMsSeguro(agoraMs, ultimoSinalValidoMs);
  bool canalDegradado = corteUmbilicalSimulado ||
                        (semSinalMs >= TIMEOUT_DEGRADACAO_MS) ||
                        (rttWanInformadoMs > SLA_RTT_MAX_MS) ||
                        videoCongelado;

  if (canalDegradado) {
    inicioLinkEstavelMs = 0;
  }

  if (corteUmbilicalSimulado || semSinalMs >= TIMEOUT_LOCAL_MS) {
    autoridadeRevogada = true;
    estadoAtual = ESTADO_3_AUTONOMO_LOCAL;
    cmdAtivo.surge = 0.0f;
    cmdAtivo.yaw   = 0.0f;
    cmdAtivo.heave = 0.0f;
  } else if (semSinalMs >= TIMEOUT_WATCHDOG_MS) {
    if (!autoridadeRevogada) {
      autoridadeRevogada = true;
      // Regra de ouro: ao disparar Watchdog de 1,50 s, limpa qualquer comando pendente
      cmdAtivo.surge = 0.0f;
      cmdAtivo.sway  = 0.0f;
      cmdAtivo.heave = 0.0f;
      cmdAtivo.yaw   = 0.0f;
    }
    if (estadoAtual < ESTADO_2_FAILSAFE_ROTA8 || estadoAtual == ESTADO_4_AGUARDA_OPERADOR) {
      estadoAtual = ESTADO_2_FAILSAFE_ROTA8;
      inicioRecuoFailsafeMs = agoraMs;
      recuoConcluido = false;
    }
  } else if (canalDegradado) {
    if (estadoAtual == ESTADO_0_NOMINAL_OCC) {
      sensores.sp_profundidade_m = sensores.profundidade_m;
      estadoAtual = ESTADO_1_DEGRADACAO;
    }
  } else {
    // Link está íntegro:
    if (autoridadeRevogada) {
      // Não retoma movimento sozinho! Só muda para o Estado 4 após 3 s estável
      if (inicioLinkEstavelMs > 0 && (agoraMs - inicioLinkEstavelMs >= TEMPO_LINK_ESTAVEL_MS)) {
        estadoAtual = ESTADO_4_AGUARDA_OPERADOR;
      }
    } else if (estadoAtual == ESTADO_1_DEGRADACAO) {
      if (inicioLinkEstavelMs > 0 && (agoraMs - inicioLinkEstavelMs >= TEMPO_LINK_ESTAVEL_MS)) {
        estadoAtual = ESTADO_0_NOMINAL_OCC;
      }
    }
  }
}

void calcularSaidaAtiva(unsigned long agoraMs, float &surgeOut, float &yawOut, float &heaveOut) {
  switch (estadoAtual) {
    case ESTADO_0_NOMINAL_OCC:
      surgeOut = cmdAtivo.surge;
      yawOut   = cmdAtivo.yaw;
      heaveOut = cmdAtivo.heave;
      // LED aceso contínuo quando em movimento, apagado quando neutro (ajuda a enxergar clique!)
      digitalWrite(PIN_LED_PLACA, (abs(surgeOut) > 1.0f || abs(yawOut) > 1.0f || abs(heaveOut) > 1.0f) ? HIGH : LOW);
      break;

    case ESTADO_1_DEGRADACAO:
    case ESTADO_4_AGUARDA_OPERADOR:
      surgeOut = 0.0f;
      yawOut   = 0.0f;
      heaveOut = constrain((sensores.sp_profundidade_m - sensores.profundidade_m) * 20.0f, -40.0f, 40.0f);
      digitalWrite(PIN_LED_PLACA, (agoraMs / 300) % 2);  // Pisca médio
      break;

    case ESTADO_2_FAILSAFE_ROTA8:
      if (!recuoConcluido && (agoraMs - inicioRecuoFailsafeMs <= DURACAO_RECUO_SEG_MS)) {
        surgeOut = -35.0f;
      } else {
        recuoConcluido = true;
        surgeOut = 0.0f;
      }
      yawOut   = 0.0f;
      heaveOut = constrain((sensores.sp_profundidade_m - sensores.profundidade_m) * 20.0f, -40.0f, 40.0f);
      digitalWrite(PIN_LED_PLACA, (agoraMs / 100) % 2);  // Pisca rápido (alerta Rota 8!)
      break;

    case ESTADO_3_AUTONOMO_LOCAL:
    default:
      surgeOut = 0.0f;
      yawOut   = 0.0f;
      heaveOut = constrain((sensores.sp_profundidade_m - sensores.profundidade_m) * 20.0f, -40.0f, 40.0f);
      digitalWrite(PIN_LED_PLACA, (agoraMs / 80) % 2);   // Pisca muito rápido
      break;
  }
}

// =============================================================================
// BLOCO 6 — INTERPRETADOR DE COMANDOS (DO RASPBERRY PI OU DO MONITOR SERIAL)
// =============================================================================
void limparTextoSeguramente(const char* origem, char* destino, size_t maxLen) {
  size_t j = 0;
  for (size_t i = 0; origem[i] != '\0' && j < maxLen - 1; i++) {
    char c = origem[i];
    if (isalnum((unsigned char)c) || c == '_' || c == '-') {
      destino[j++] = (char)toupper((unsigned char)c);
    }
  }
  destino[j] = '\0';
  if (j == 0) {
    strncpy(destino, "CMD", maxLen - 1);
    destino[maxLen - 1] = '\0';
  }
}

void processarSinalVitalEComando(long seq, const char* btnRaw, float s, float sw, float h, float y, unsigned long rtt, unsigned long vid, unsigned long tInicioUs) {
  unsigned long agoraMs = millis();

  // 1. Filtro Anti-Replay: rejeita pacotes com número de sequência menor ou igual ao último aceito
  if (seq > 0 && seq <= ultimoSeqAceito) {
    pacotesDescartadosSeq++;
    unsigned long procUs = micros() - tInicioUs;
    enviarTelemetriaJson("SEQ_DROP", seq, procUs);
    return;
  }

  if (seq > 0) {
    ultimoSeqAceito = seq;
  } else {
    ultimoSeqAceito++;
    seq = ultimoSeqAceito;
  }

  ultimoSinalValidoMs   = agoraMs;
  rttWanInformadoMs     = rtt;
  idadeVideoInformadaMs = vid;
  videoCongelado        = (vid > 350);
  corteUmbilicalSimulado = false;

  if (inicioLinkEstavelMs == 0) {
    inicioLinkEstavelMs = agoraMs;
  }

  // Atualiza estado imediatamente para responder com precisão ao botão clicado
  atualizarMaquinaEstados(agoraMs);

  limparTextoSeguramente(btnRaw, cmdAtivo.botao, sizeof(cmdAtivo.botao));
  cmdAtivo.seq = seq;

  // Só altera a força dos propulsores se a autoridade estiver no OCC (Estado 0)
  if (!autoridadeRevogada && !videoCongelado && estadoAtual == ESTADO_0_NOMINAL_OCC) {
    cmdAtivo.surge = constrain(s, -100.0f, 100.0f);
    cmdAtivo.sway  = constrain(sw, -100.0f, 100.0f);
    cmdAtivo.heave = constrain(h, -100.0f, 100.0f);
    cmdAtivo.yaw   = constrain(y, -100.0f, 100.0f);
  }

  float surgeOut = 0.0f, yawOut = 0.0f, heaveOut = 0.0f;
  calcularSaidaAtiva(agoraMs, surgeOut, yawOut, heaveOut);
  simularMotoresESensores(0.020f, surgeOut, yawOut, heaveOut);

  unsigned long procUs = micros() - tInicioUs;
  enviarTelemetriaJson("CMD_ACK", seq, procUs);
}

void processarLinhaRecebida(const char* linhaBruta) {
  unsigned long tInicioUs = micros();

  // Caso 1: Pacote completo vindo da Raspberry Pi com o botão pressionado no PC
  // Exemplo: CMD:SEQ=42,BTN=CIMA,S=45.0,W=0.0,H=0.0,Y=0.0,RTT=60,VID=70
  if (strncmp(linhaBruta, "CMD:", 4) == 0) {
    long seq = 0;
    char btn[24] = "CMD";
    float s = 0, sw = 0, h = 0, y = 0;
    unsigned long rtt = rttWanInformadoMs;
    unsigned long vid = idadeVideoInformadaMs;

    int lidos = sscanf(
      linhaBruta + 4,
      "SEQ=%ld,BTN=%23[^,],S=%f,W=%f,H=%f,Y=%f,RTT=%lu,VID=%lu",
      &seq, btn, &s, &sw, &h, &y, &rtt, &vid
    );
    if (lidos >= 6) {
      processarSinalVitalEComando(seq, btn, s, sw, h, y, rtt, vid, tInicioUs);
    }
    return;
  }

  // Caso 2: Heartbeat periódico da Raspberry Pi (não muda o movimento, só mantém o link vivo)
  // Exemplo: HB:SEQ=43,RTT=62,VID=75
  if (strncmp(linhaBruta, "HB:", 3) == 0) {
    long seq = 0;
    unsigned long rtt = rttWanInformadoMs, vid = idadeVideoInformadaMs;
    if (sscanf(linhaBruta + 3, "SEQ=%ld,RTT=%lu,VID=%lu", &seq, &rtt, &vid) >= 1) {
      if (seq > ultimoSeqAceito) {
        ultimoSeqAceito = seq;
        ultimoSinalValidoMs = millis();
        rttWanInformadoMs = rtt;
        idadeVideoInformadaMs = vid;
        videoCongelado = (vid > 350);
        corteUmbilicalSimulado = false;
        if (inicioLinkEstavelMs == 0) inicioLinkEstavelMs = millis();
      }
      unsigned long procUs = micros() - tInicioUs;
      enviarTelemetriaJson("HB_ACK", seq, procUs);
    }
    return;
  }

  // Caso 3: Controle do modo de heartbeat interno (0 = real pela RPi, 1 = auto p/ testar só USB)
  if (strcmp(linhaBruta, "AUTO_HB:0") == 0) {
    autoHeartbeatInterno = false;
    ultimoSeqAceito = 0; // Sincroniza contador anti-replay ao iniciar conexão com a RPi
    return;
  }
  if (strcmp(linhaBruta, "AUTO_HB:1") == 0) {
    autoHeartbeatInterno = true;
    ultimoSinalValidoMs = millis();
    return;
  }

  // Caso 4: Comandos de injeção de falhas e confirmação humana de retomada
  if (strcasecmp(linhaBruta, "DROP") == 0 || strcasecmp(linhaBruta, "FAULT_CMD_ONLY") == 0) {
    autoHeartbeatInterno = false;
    inicioLinkEstavelMs = 0;
    snprintf(cmdAtivo.botao, sizeof(cmdAtivo.botao), "FALHA_CMD");
    enviarTelemetriaJson("EVENTO_FALHA", ultimoSeqAceito, micros() - tInicioUs);
    return;
  }
  if (strcasecmp(linhaBruta, "FAULT_VIDEO_FREEZE") == 0) {
    videoCongelado = true;
    idadeVideoInformadaMs = 1850;
    inicioLinkEstavelMs = 0;
    atualizarMaquinaEstados(millis());
    float sO, yO, hO;
    calcularSaidaAtiva(millis(), sO, yO, hO);
    simularMotoresESensores(0.020f, sO, yO, hO);
    enviarTelemetriaJson("EVENTO_VIDEO_FREEZE", ultimoSeqAceito, micros() - tInicioUs);
    return;
  }
  if (strcasecmp(linhaBruta, "VIDEO_OK") == 0 || strcasecmp(linhaBruta, "LINK_OK") == 0) {
    videoCongelado = false;
    corteUmbilicalSimulado = false;
    idadeVideoInformadaMs = 70;
    ultimoSinalValidoMs = millis();
    if (inicioLinkEstavelMs == 0) inicioLinkEstavelMs = millis();
    enviarTelemetriaJson("LINK_OK", ultimoSeqAceito, micros() - tInicioUs);
    return;
  }
  if (strcasecmp(linhaBruta, "FAULT_UMBILICAL_CUT") == 0) {
    corteUmbilicalSimulado = true;
    autoHeartbeatInterno = false;
    atualizarMaquinaEstados(millis());
    float sO, yO, hO;
    calcularSaidaAtiva(millis(), sO, yO, hO);
    simularMotoresESensores(0.020f, sO, yO, hO);
    enviarTelemetriaJson("EVENTO_UMBILICAL", ultimoSeqAceito, micros() - tInicioUs);
    return;
  }
  if (strcasecmp(linhaBruta, "CONFIRM_RESUME") == 0 || strcasecmp(linhaBruta, "RETOMAR") == 0) {
    if (!corteUmbilicalSimulado && !videoCongelado && (millis() - ultimoSinalValidoMs < TIMEOUT_DEGRADACAO_MS)) {
      autoridadeRevogada = false;
      recuoConcluido = false;
      estadoAtual = ESTADO_0_NOMINAL_OCC;
      cmdAtivo = {ultimoSeqAceito, 0.0f, 0.0f, 0.0f, 0.0f, "RETOMADO"};
      float sO, yO, hO;
      calcularSaidaAtiva(millis(), sO, yO, hO);
      simularMotoresESensores(0.020f, sO, yO, hO);
      enviarTelemetriaJson("RETOMADA_OK", ultimoSeqAceito, micros() - tInicioUs);
    } else {
      enviarTelemetriaJson("RETOMADA_NEGADA", ultimoSeqAceito, micros() - tInicioUs);
    }
    return;
  }
  if (strncmp(linhaBruta, "INJECT_OLD_SEQ:", 15) == 0) {
    long seqVelho = atol(linhaBruta + 15);
    processarSinalVitalEComando(seqVelho, "ANTIGO", 30.0f, 0.0f, 0.0f, 0.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
    return;
  }

  // Caso 5: Atalhos simples para você testar digitando direto no Monitor Serial da Arduino IDE!
  long proxSeq = ultimoSeqAceito + 1;
  if (strcasecmp(linhaBruta, "CIMA") == 0 || strcasecmp(linhaBruta, "W") == 0) {
    processarSinalVitalEComando(proxSeq, "CIMA", 45.0f, 0.0f, 0.0f, 0.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
  } else if (strcasecmp(linhaBruta, "BAIXO") == 0 || strcasecmp(linhaBruta, "S") == 0) {
    processarSinalVitalEComando(proxSeq, "BAIXO", -35.0f, 0.0f, 0.0f, 0.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
  } else if (strcasecmp(linhaBruta, "ESQ") == 0 || strcasecmp(linhaBruta, "ESQUERDA") == 0 || strcasecmp(linhaBruta, "A") == 0) {
    processarSinalVitalEComando(proxSeq, "ESQUERDA", 0.0f, 0.0f, 0.0f, -30.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
  } else if (strcasecmp(linhaBruta, "DIR") == 0 || strcasecmp(linhaBruta, "DIREITA") == 0 || strcasecmp(linhaBruta, "D") == 0) {
    processarSinalVitalEComando(proxSeq, "DIREITA", 0.0f, 0.0f, 0.0f, 30.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
  } else if (strcasecmp(linhaBruta, "SUBIR") == 0) {
    processarSinalVitalEComando(proxSeq, "SUBIR", 0.0f, 0.0f, -35.0f, 0.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
  } else if (strcasecmp(linhaBruta, "DESCER") == 0) {
    processarSinalVitalEComando(proxSeq, "DESCER", 0.0f, 0.0f, 35.0f, 0.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
  } else if (strcasecmp(linhaBruta, "PARAR") == 0 || strcasecmp(linhaBruta, "STOP") == 0 || strcasecmp(linhaBruta, "PING") == 0) {
    processarSinalVitalEComando(proxSeq, "PARAR", 0.0f, 0.0f, 0.0f, 0.0f, rttWanInformadoMs, idadeVideoInformadaMs, tInicioUs);
  }
}

void lerPortaSerialNaoBloqueante() {
  static char rxBuffer[200];
  static size_t rxIdx = 0;

  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      rxBuffer[rxIdx] = '\0';
      if (rxIdx > 0) {
        processarLinhaRecebida(rxBuffer);
      }
      rxIdx = 0;
    } else if (rxIdx < sizeof(rxBuffer) - 1) {
      rxBuffer[rxIdx++] = c;
    } else {
      rxIdx = 0;
    }
  }
}

// =============================================================================
// BLOCO 7 — SETUP E LOOP PRINCIPAL DE 50 HZ (A CADA 20 MS)
// =============================================================================
unsigned long ultimoCiclo50HzMs   = 0;
unsigned long ultimoEnvio10HzMs    = 0;

void setup() {
  pinMode(PIN_LED_PLACA, OUTPUT);
  digitalWrite(PIN_LED_PLACA, LOW);

  Serial.begin(BAUD_SERIAL);
  Serial.setTimeout(10);
  delay(400);

  ultimoSinalValidoMs = millis();
  inicioLinkEstavelMs = millis();

  // Mensagem inicial para identificar o firmware quando abrir no Monitor Serial ou RPi
  enviarTelemetriaJson("BOOT_OK", 0, 0);
}

void loop() {
  // 1. Lê instantaneamente qualquer comando que chegou da Raspberry Pi / Monitor Serial
  lerPortaSerialNaoBloqueante();

  // Lê millis() DEPOIS da Serial para evitar underflow unsigned (agoraMs < ultimoSinalValidoMs)
  unsigned long agoraMs = millis();

  // 2. Se estiver em teste isolado sem Raspberry Pi, mantém heartbeat automático sem inflar SEQ externo
  if (autoHeartbeatInterno && !corteUmbilicalSimulado && (deltaMsSeguro(agoraMs, ultimoSinalValidoMs) >= 100)) {
    ultimoSinalValidoMs = agoraMs;
    if (inicioLinkEstavelMs == 0) inicioLinkEstavelMs = agoraMs;
  }

  // 3. A cada 20 ms (50 Hz): atualiza proteção, motores fictícios e sensores fictícios
  if (agoraMs - ultimoCiclo50HzMs >= CICLO_CONTROLE_MS) {
    float dt_s = (agoraMs - ultimoCiclo50HzMs) / 1000.0f;
    if (dt_s <= 0.0f || dt_s > 0.2f) dt_s = 0.020f;
    ultimoCiclo50HzMs = agoraMs;

    atualizarMaquinaEstados(agoraMs);

    float surgeOut = 0.0f, yawOut = 0.0f, heaveOut = 0.0f;
    calcularSaidaAtiva(agoraMs, surgeOut, yawOut, heaveOut);
    simularMotoresESensores(dt_s, surgeOut, yawOut, heaveOut);

    // 4. A cada 100 ms (10 Hz): cospe linha JSON contínua com o estado atual dos sensores
    if (agoraMs - ultimoEnvio10HzMs >= INTERVALO_TELEMETRIA_MS) {
      ultimoEnvio10HzMs = agoraMs;
      enviarTelemetriaJson("TELEMETRIA", ultimoSeqAceito, 0);
    }
  }
}
