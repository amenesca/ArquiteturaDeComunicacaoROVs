# Relatório Técnico de Simulação e Validação de Hipóteses — Desafio 1 (D01)
**HackIES 2026 · BRS Robótica Submarina — Operação Remota de ROVs**

> **Nota de Transparência Metodológica (Conformidade com o Edital HackIES 2026):**
> Em estrito cumprimento às diretrizes do Desafio 1, este documento distingue claramente os **parâmetros adotados como hipóteses de projeto** (baseados em literatura offshore e pilotos da Bacia de Campos) dos **resultados obtidos por simulação computacional e emulação real de sockets UDP/TCP em loopback**.

---

## 1. Síntese Executiva da Validação de Hipóteses

| Código | Hipótese de Projeto Declarada | Valor / Limiar Adotado | Resultado Obtido na Simulação | Status |
| :--- | :--- | :--- | :--- | :--- |
| **H1** | Latência Fim a Fim (RTT) c/ OCC em Macaé | **<= 250 ms** em todas as rotas | Rota 1: **52.3 ms** · Rota 2: **93.2 ms** · Pico Missão: **106.6 ms** | **VALIDADA** |
| **H2** | Banda Upload (>= 6 Mbps) e Download (>= 400 kbps) c/ Vídeo Adaptativo | 10 Mbps (Up) / 1,5 Mbps (Down) | Adaptação automática **1080p60 -> 720p30 -> 480p30** sob perda de até 14% sem congelar | **VALIDADA** |
| **H3** | Cobertura 4G/LTE até 20 km e Failover SD-WAN c/ Histerese | Comutação p/ Starlink LEO se perda > 8%, RTT > 180 ms ou d > 20 km | Transição sem perda de sessão e retorno estabilizado após **10 s de histerese** (RTT médio **70.0 ms**) | **VALIDADA** |
| **H4** | Engenharia de Tráfego QoS DiffServ (UDP EF vs. TCP Best-Effort) | Fila prioritária estrita p/ Comandos e Heartbeat (DSCP 46) | Atraso máximo de fila do comando: **2.00 ms** com QoS vs. **519.7 ms** sem QoS (FIFO) | **VALIDADA** |
| **H5** | Gatilho Determinístico Edge Fail-Safe (Watchdog Timer) | Timeout > 0,5 s (Hovering) e **1,5 s a 2,0 s** (Estacionamento/Recuo Ativo) | Acionamento exato da Rota 8 (< 5 ms) em **t = +0,5 s** e recuo autônomo em **t = +1,8 s** | **VALIDADA** |

---

## 2. Decomposição Matemática de Latência nas 8 Rotas (Modelo de Kurose)

Aplicando a equação clássica de redes de pacotes:
$$d_{\text{fim a fim}} = \sum \left( d_{\text{proc}} + d_{\text{fila}} + d_{\text{trans}} + d_{\text{prop}} \right)$$

| Rota Arquitetural | $d_{\text{proc}}$ (RTT) | $d_{\text{fila}}$ (RTT) | $d_{\text{trans}}$ (RTT) | $d_{\text{prop}}$ (RTT) | RTT Simulado (Faixa Esperada) | Jitter ($\sigma$) | Avaliação (< 250 ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Rota 1 (Fibra + 4G/LTE)** | 33.60 ms | 16.60 ms | 0.79 ms | 1.27 ms | **52.26 ms** (40–65 ms) | ±5.09 ms | VALIDADA (<= 250 ms) |
| **Rota 2 (Starlink no Navio)** | 42.60 ms | 40.60 ms | 0.69 ms | 9.34 ms | **93.23 ms** (75–120 ms) | ±13.44 ms | VALIDADA (<= 250 ms) |
| **Rota 3 (Ponte Starlink FPSO)** | 54.60 ms | 52.60 ms | 1.34 ms | 9.41 ms | **117.95 ms** (90–150 ms) | ±14.32 ms | VALIDADA (<= 250 ms) |
| **Rota 4 (Assimétrica QoS Direta)** | 95.40 ms | 28.60 ms | 0.71 ms | 5.31 ms | **130.02 ms** (110–145 ms) | ±10.16 ms | VALIDADA (<= 250 ms) |
| **Rota 5 (Assimétrica Inversa)** | 95.30 ms | 28.60 ms | 0.76 ms | 5.31 ms | **129.97 ms** (110–145 ms) | ±10.16 ms | VALIDADA (<= 250 ms) |
| **Rota 6 (Direta no FPSO)** | 28.60 ms | 5.00 ms | 0.15 ms | 1.21 ms | **34.95 ms** (30–90 ms) | ±1.17 ms | VALIDADA (<= 250 ms) |
| **Rota 7 (4G/5G Costeiro)** | 24.60 ms | 11.60 ms | 0.51 ms | 0.11 ms | **36.81 ms** (25–50 ms) | ±3.55 ms | VALIDADA (<= 250 ms) |
| **Rota 8 (Fail-Safe Local)** | 3.00 ms | 1.00 ms | 0.13 ms | 0.01 ms | **4.14 ms** (1–5 ms) | ±0.32 ms | VALIDADA (<= 250 ms) |
| **Benchmark Europa (~10.000 km)** | 44.60 ms | 31.60 ms | 1.15 ms | 101.27 ms | **178.62 ms** (+picos > 260 ms sob fila) | ±6.91 ms | **Risco de Violação** |

---

## 3. Bancada de Testes com Sockets Reais (UDP DSCP 46 + TCP Confiável)

O script executou uma bancada de comunicação real via sockets `AF_INET` entre o cliente **OCC Macaé** e o servidor **Topside Edge (Navio RSV)**:

- **Marcação de Qualidade de Serviço (DiffServ):** `DSCP 46 (EF / TOS 0xB8)`
- **Pacotes UDP de Controle/Heartbeat Enviados:** `60` pacotes binários de 64 bytes (Perda: `0.0%`)
- **RTT Médio Medido no Socket UDP — Rota 1 (Fibra + 4G/LTE):** `48.2 ms` (Jitter: `±2.52 ms`)
- **RTT Médio Medido no Socket UDP — Rota 2 (Starlink LEO):** `91.37 ms` (Jitter: `±6.0 ms`)
- **Canal TCP de Telemetria Crítica e Logs:** `40960 bytes` transferidos com `100% de integridade e ordenação` em `0.53 ms`.

---

## 4. Gráficos Gerados para o Documento de Ideação e Vídeo Pitch

1. `resultados/graficos/01_matriz_8_rotas_latencia.png` — Decomposição de atraso ($d_{\text{proc}}, d_{\text{fila}}, d_{\text{trans}}, d_{\text{prop}}$) nas 8 rotas e comparação com o trânsito intercontinental da Europa.
2. `resultados/graficos/02_simulacao_missao_sdwan_failover.png` — Linha do tempo de 300 s demonstrando failover automático 4G $\rightarrow$ Starlink LEO, janela de histerese de 10 s, Rota 4 assimétrica e transição ao cruzar 20 km do FPSO.
3. `resultados/graficos/03_qos_video_adaptativo_udp_tcp.png` — Comportamento das 4 classes de prioridade QoS sob degradação severa de banda e perda de até 14%, comprovando a proteção dos comandos de pilotagem.
4. `resultados/graficos/04_fsm_failsafe_watchdog.png` — Resposta determinística do *Watchdog Timer* no console de superfície (Estágios 0, 1, 2 e 3) durante micro-corte e blackout de WAN.
