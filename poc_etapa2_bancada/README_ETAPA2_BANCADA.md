# Guia da Bancada HIL Sem Motores/Sensores Físicos — Etapa 2 (HACKIES 2026 · Desafio 1)

Este diretório contém a implementação **Hardware-in-the-Loop (HIL)** para a **Etapa 2 Presencial (03/12/2026)**:

**Fluxo real de ponta a ponta:**
`PC (Cockpit HTML)` $\rightarrow$ `Celular (Wi-Fi / 4G)` $\rightarrow$ `Raspberry Pi 4 (Gateway)` $\rightarrow$ `USB Serial` $\rightarrow$ `ESP32 (Simulador de Motores + Sensores Fictícios)` $\rightarrow$ `USB Serial` $\rightarrow$ `Raspberry Pi 4` $\rightarrow$ `Celular` $\rightarrow$ `PC (calcula o Tempo Real de Ida e Volta)`

---

## 1. Arquivos em `poc_etapa2_bancada`

| Arquivo | Papel na Bancada |
| :--- | :--- |
| [esp32_rov_bancada_hil.ino](esp32_rov_bancada_hil/esp32_rov_bancada_hil.ino) | **Firmware Virtual do ROV no ESP32 (sem necessidade de motores ou sensores físicos):** recebe os botões enviados pela Raspberry Pi (`CIMA`, `BAIXO`, `ESQUERDA`, `DIREITA`, `SUBIR`, `DESCER`, `PARAR`), aplica o filtro Anti-Replay (`SEQ`) e a Máquina de Estados de 5 estágios (Tabela 5), simula os PWMs virtuais dos propulsores e gera leituras fictícias coerentes de profundidade, rumo, pitch, temperatura da água, tensão da bateria e corrente elétrica, cuspindo tudo em JSON na Serial junto com `seq_echo` e `esp_proc_us`. |
| [rpi_gateway_borda.py](rpi_gateway_borda.py) | **Gateway na Raspberry Pi 4 + Ponte USB Serial Real:** conecta-se automaticamente ao ESP32 em `/dev/ttyUSB*` ou `/dev/ttyACM*`, envia os comandos vindos da rede para o ESP32, aguarda o `CMD_ACK` real do microcontrolador medindo a latência do trecho USB (`rtt_usb_esp32_ms`), mantém heartbeat a $10\text{ Hz}$ e devolve tudo para o navegador do PC. |
| [cockpit_ao_vivo.html](cockpit_ao_vivo.html) | **Interface no Computador (OCC Macaé):** possui botões direcionais (e atalhos de teclado `W/A/S/D`, `Setas`, `Q/E` e `Espaço`), mede o **Tempo Real de Ida e Volta** em milissegundos entre o clique no PC e o retorno da resposta do ESP32, exibe o output calculado pelo ESP32 e as leituras fictícias dos sensores. |
| [configurar_rede_netem_qos.sh](configurar_rede_netem_qos.sh) | Emulador `tc netem` + `DSCP 46` no Linux para aplicar latências de Rotas 1 a 5 nos dois celulares (`wlan0` / `usb0`). |
| [ensaios_etapa2_avaliacao.py](ensaios_etapa2_avaliacao.py) | Script automatizado que gera relatórios CSV/Markdown e gráficos P50/P95 em `resultados_etapa2/`. |

---

## 2. Como Gravar e Testar o ESP32 Passo a Passo

### Passo 1 — Gravar o firmware no ESP32 (pelo script já configurado no PC)
Com o ESP32 conectado via cabo USB de dados:

```bash
bash CodigosTestes/upload_e_monitor.sh poc_etapa2_bancada/esp32_rov_bancada_hil --monitor
```

> **Dica para estudar só o ESP32 antes de ligar na Raspberry Pi:**
> No Monitor Serial (`115200 bps`, final de linha `Newline`), você pode digitar diretamente `CIMA`, `BAIXO`, `ESQ`, `DIR`, `SUBIR`, `DESCER`, `PARAR`, `DROP` (dispara Failsafe em `1,50 s`), `LINK_OK` e `RETOMAR` para ver o JSON e o LED azul da placa (`GPIO 2`) reagirem na hora.

### Passo 2 — Rodar a bancada completa com o Raspberry Pi (ou direto no PC para teste)
1. Inicie o gateway na Raspberry Pi (ou no PC conectado ao ESP32):
   ```bash
   python3 poc_etapa2_bancada/rpi_gateway_borda.py --port 8080
   ```
2. Pelo celular conectado à mesma rede/hotspot da Raspberry Pi, abra no navegador do computador:
   `http://<IP_DA_RASPBERRY>:8080` *(ou `http://localhost:8080` se estiver rodando tudo no mesmo PC)*.
3. Confirme que o selo no topo ficou verde: **`ESP32 USB CONECTADO (/dev/ttyUSB0)`**.
4. Pressione **⬆️ Cima / Frente** (ou a tecla `W` / seta pra cima) e observe:
   - O tempo real de **Ida e Volta (PC ↔ Celular ↔ RPi ↔ ESP32 ↔ PC)** em milissegundos;
   - O tempo apenas do cabo **USB (`RPi ↔ ESP32`)** e o processamento em **microssegundos (`esp_proc_us`)** dentro do ESP32;
   - A resposta exata cuspida pelo ESP32 (`AVANCANDO PARA FRENTE (+45%)`), os PWMs (`1680 us`), o aumento da **Corrente Virtual (A)** e a inclinação **Pitch** reagindo!
