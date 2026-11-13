# Arquitetura de Comunicação para Operação Remota de ROVs — Desafio 1 (D01)
**HackIES 2026 · BRS Robótica Submarina**

Este repositório contém a **Bancada de Simulação Computacional, Emulação de Sockets (UDP/TCP) e Validação de Hipóteses de Rede** para a operação remota de ROVs da BRS Robótica Submarina a partir do **Centro de Controle em Terra (OCC) em Macaé-RJ**.

---

## 1. O que temos que entregar no Desafio 1 (HackIES 2026)

De acordo com o edital oficial e os estudos consolidados no NotebookLM (*"Operação Remota de ROVs"* / conversa *"Ideias para Desafio de ROV"*):
- **Escopo Técnico Obrigatório:**
  1. Arquitetura física e lógica de comunicação em 3 camadas: **OCC Macaé (Terra)** $\leftrightarrow$ **Unidade de Superfície (Navio RSV / FPSO)** $\leftrightarrow$ **Sistema Submerso (ROV via Cabo Umbilical)**.
  2. Especificação dos enlaces híbridos (**Fibra Submarina + 4G/5G LTE Privativo Offshore até 20 km** e **Satélite LEO Starlink**) e matriz com as **8 combinações de rotas (simétricas, assimétricas e de contingência)**.
  3. Engenharia de tráfego e segregação de protocolos (**UDP com QoS DiffServ DSCP 46 EF** para comandos/heartbeat e **UDP RTP/WebRTC adaptativo** para vídeo vs. **TCP** para telemetria crítica, alarmes e logs).
  4. Monitoramento contínuo de conexão e protocolo de resposta a interrupções (**Máquina de Estados Finitos — Edge Fail-Safe** no console de superfície com *watchdog timer*).
  5. **Rigor Metodológico:** Distinguir explicitamente o que é **hipótese de projeto fundamentada** do que foi **simulado/emulado em bancada de software**.
- **Entregáveis da Etapa 1 (até 14/11/2026 — 40% da nota):**
  1. **Documento de Ideação (Relatório Técnico PDF)** com os diagramas, matriz de 8 rotas, equacionamento e gráficos de validação.
  2. **Vídeo Explicativo / Pitch (até 5 minutos)** apresentando a arquitetura e demonstrando a simulação funcionando.

---

## 2. Estrutura do Repositório

- [`simulador_rov.py`](./simulador_rov.py): Motor completo de simulação em Python que executa:
  1. **Equacionamento de Latência de Kurose** ($d_{\text{fim\_a\_fim}} = \sum (d_{\text{proc}} + d_{\text{fila}} + d_{\text{trans}} + d_{\text{prop}})$) para todas as **8 Rotas** e comparação com o benchmark histórico de operação a partir da Europa (~10.000 km).
  2. **Simulação de Missão Offshore (300 s)** validando o raio de cobertura 4G/LTE de 20 km, o failover automático SD-WAN para Starlink LEO (perda > 8% ou RTT > 180 ms), a janela de histerese de 10 s (anti-*flapping*) e o roteamento assimétrico QoS (Rota 4).
  3. **Simulação de Engenharia de Tráfego (QoS DiffServ)** sob congestionamento severo e perda de pacotes (até 14%), demonstrando a proteção da fila estrita de comandos UDP (< 2 ms) e a adaptação dinâmica de resolução de vídeo (1080p60 $\rightarrow$ 720p30 $\rightarrow$ 480p30).
  4. **Simulação da Máquina de Estados Finitos (FSM) do Edge Fail-Safe**, validando os Estágios 0, 1 (> 0,5 s: *Hovering* local *Auto-Depth*/*Auto-Heading*), 2 (> 1,5–2,0 s: estacionamento ativo e recuo autônomo de 2–3 m) e 3 (> 15 s: *handover* para o console local na Rota 8 < 5 ms).
  5. **Bancada de Sockets Reais (`AF_INET` UDP DSCP 46 + TCP)** em *loopback* medindo envio real de comandos binários, *heartbeat* e sincronização ordenada de logs via TCP.
- [`dashboard_simulador.html`](./dashboard_simulador.html): Cockpit visual interativo em tempo real (HTML5/JS) ideal para gravação do **Vídeo Pitch de 5 minutos**, permitindo alternar entre as 8 rotas, mover o navio RSV (0 a 28 km), injetar perda/jitter e disparar o *Blackout WAN* para visualizar o *Watchdog Fail-Safe*.
- [`firmware_esp32_failsafe/firmware_esp32_failsafe.ino`](./firmware_esp32_failsafe/firmware_esp32_failsafe.ino): Firmware embarcado em C++ (Arduino IDE para **ESP32**) que implementa fisicamente a **Máquina de Estados Finitos (FSM) do Fail-Safe e a Rota 8 (Malha Fechada Local < 5 ms)** com *Watchdog Timer*, controladores PID de *Auto-Depth* e *Auto-Heading*, recuo autônomo de 2–3 metros, geração PWM de 50 Hz (`1100` a `1900 µs`) para ESCs subaquáticos e bancada de testes via Monitor Serial / RS-485.
- [`resultados/RELATORIO_VALIDACAO_HIPOTESES.md`](./resultados/RELATORIO_VALIDACAO_HIPOTESES.md): Relatório consolidado com tabelas e métricas geradas pela simulação.
- `resultados/graficos/*.png`: As 4 pranchas gráficas de alta resolução prontas para inclusão no Documento de Ideação e nos slides do Pitch.
- `resultados/dados/*.csv` e `resumo_validacao.json`: Dados brutos auditáveis da simulação.

---

## 3. Como Executar

```bash
# 1. Executar a simulação matemática, bancada de sockets UDP/TCP e gerar gráficos:
python3 simulador_rov.py

# 2. Abrir o Cockpit Interativo no navegador (para demonstração no Vídeo Pitch):
xdg-open dashboard_simulador.html
```
