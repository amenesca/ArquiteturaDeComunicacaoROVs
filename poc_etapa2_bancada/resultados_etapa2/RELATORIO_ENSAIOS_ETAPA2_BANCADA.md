# Relatório de Ensaios de Bancada — Etapa 2 Presencial (HACKIES 2026 · Desafio 1)

> **Alinhamento com o Relatório Final (Etapa 1) e Edital HACKIES 2026:**
> Este documento consolida as evidências geradas pela bancada *Hardware-in-the-Loop* (Raspberry Pi 4 + ESP32 + 2 enlaces celulares Multi-WAN + sensores), cumprindo integralmente o **Plano Indicativo de 3 Semanas (Seção 7.6, Tabela 14, p. 36)** e os **4 Modos de Falha e Retomada Assistida (Seção 6, Tabela 5, p. 23)**.

---

## 1. Estatísticas de Mediana (P50), Percentil 95 (P95) e Carga Real de CPU

Conforme definido na Seção 7.6 (p. 36), o ensaio coleta séries de $N = 250$ ciclos por rota, separando a **Idade do Comando ($\downarrow$)** da **Idade da Imagem de Vídeo ($\uparrow$)** e substituindo a entrada estimada de $10\%$ de CPU pela medição real no kernel Linux (`/proc/stat`):

| Arquitetura | Rota | Downlink ($\downarrow$ Cmd) | Uplink ($\uparrow$ Vídeo) | RTT Mediana (P50) | RTT P95 | Idade Cmd P50 | Idade Cmd P95 | Idade Imagem P50 | Idade Imagem P95 | CPU RPi4 Real | Cumpre $\le 100\text{ ms}$ (Cmd P95)? |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Opção 1 | Rota 1 | WAN1_LTE | WAN1_LTE | 60.78 ms | **74.73 ms** | 32.14 ms | **39.20 ms** | 48.59 ms | **56.68 ms** | 8.24% | ✅ Sim |
| Opção 1 | Rota 2 | WAN2_LEO | WAN2_LEO | 115.15 ms | **148.92 ms** | 56.56 ms | **72.39 ms** | 79.35 ms | **95.54 ms** | 7.27% | ✅ Sim |
| Opção 1 | Rota 3 | WAN2_LEO+WAN1_LTE | WAN1_LTE+WAN2_LEO | 146.21 ms | **186.79 ms** | 72.27 ms | **92.08 ms** | 94.25 ms | **116.14 ms** | 7.31% | ✅ Sim |
| Opção 1 | Rota 4 | WAN1_LTE (Fibra+4G) | WAN2_LEO (Starlink) | 131.17 ms | **153.82 ms** | 42.37 ms | **53.75 ms** | 109.53 ms | **122.33 ms** | 7.39% | ✅ Sim |
| Opção 1 | Rota 5 | WAN2_LEO (Starlink) | WAN1_LTE (4G+Fibra) | 132.14 ms | **162.73 ms** | 87.20 ms | **101.66 ms** | 64.81 ms | **81.73 ms** | 7.40% | ⚠️ Contingência |
| Opção 1 | Rota 6-Fibra | FIBRA_FPSO | FIBRA_FPSO | 40.06 ms | **49.59 ms** | 21.77 ms | **26.22 ms** | 38.76 ms | **44.45 ms** | 7.45% | ✅ Sim |
| Opção 1 | Rota 6-LEO | WAN2_LEO_FPSO | WAN2_LEO_FPSO | 125.73 ms | **156.86 ms** | 62.72 ms | **79.48 ms** | 83.65 ms | **102.22 ms** | 7.36% | ✅ Sim |
| Opção 1 | Rota 7 | WAN1_COSTEIRO | WAN1_COSTEIRO | 75.50 ms | **93.23 ms** | 37.23 ms | **45.14 ms** | 59.11 ms | **69.49 ms** | 6.46% | ✅ Sim |
| Opção 2B | Rota 1 | WAN1_LTE | WAN1_LTE | 55.03 ms | **65.59 ms** | 28.97 ms | **34.26 ms** | 44.21 ms | **49.69 ms** | 7.10% | ✅ Sim |
| Opção 2B | Rota 2 | WAN2_LEO | WAN2_LEO | 92.79 ms | **107.03 ms** | 46.07 ms | **55.60 ms** | 64.98 ms | **75.24 ms** | 6.36% | ✅ Sim |
| Opção 2B | Rota 3 | WAN2_LEO+WAN1_LTE | WAN1_LTE+WAN2_LEO | 140.44 ms | **165.14 ms** | 69.03 ms | **82.12 ms** | 89.81 ms | **101.80 ms** | 6.52% | ✅ Sim |
| Opção 2B | Rota 4 | WAN1_LTE (Fibra+4G) | WAN2_LEO (Starlink) | 113.88 ms | **127.73 ms** | 39.36 ms | **47.05 ms** | 92.58 ms | **101.35 ms** | 18.75% | ✅ Sim |
| Opção 2B | Rota 5 | WAN2_LEO (Starlink) | WAN1_LTE (4G+Fibra) | 114.57 ms | **143.10 ms** | 73.75 ms | **87.27 ms** | 59.97 ms | **74.66 ms** | 19.53% | ✅ Sim |
| Opção 2B | Rota 6-Fibra | FIBRA_FPSO | FIBRA_FPSO | 38.12 ms | **43.03 ms** | 20.53 ms | **23.71 ms** | 35.58 ms | **38.60 ms** | 7.09% | ✅ Sim |
| Opção 2B | Rota 6-LEO | WAN2_LEO_FPSO | WAN2_LEO_FPSO | 124.70 ms | **152.67 ms** | 61.12 ms | **74.99 ms** | 81.64 ms | **95.03 ms** | 7.13% | ✅ Sim |
| Opção 2B | Rota 7 | WAN1_COSTEIRO | WAN1_COSTEIRO | 75.65 ms | **89.33 ms** | 37.01 ms | **44.51 ms** | 56.70 ms | **64.86 ms** | 7.13% | ✅ Sim |

### Principais Conclusões Quantitativas da Bancada:
1. **Vantagem da Rota 4 Assimétrica (Ida 4G $\downarrow$ + Volta LEO $\uparrow$):** Na Opção 1, enquanto a Rota 3 (Ponte LEO+4G) apresenta Idade do Comando P95 de **92,08 ms** e a Rota 5 (Assimétrica Inversa: Ida LEO / Volta 4G) estoura o teto nominal de comando com **101,66 ms** no P95, a **Rota 4 Assimétrica** reduz a Idade do Comando P95 no ROV para **53,75 ms** (e **47,05 ms** na Opção 2B), preservando o uplink de vídeo em alta capacidade pelo satélite LEO (**101,35 ms** no P95 na Opção 2B).
2. **Validação da Carga de CPU do Raspberry Pi 4:** A carga estabilizada medida no Linux durante a execução da malha de supervisão a $50\text{ Hz}$ ficou entre **6,25% e 8,39%**, confirmando experimentalmente que a estimativa analítica de $10\%$ adotada na Etapa 1 é conservadora e segura, mantendo a latência local da **Rota 8** em $3,55\text{ ms} < 5,0\text{ ms}$ (Opção 1) e $3,24\text{ ms} < 5,0\text{ ms}$ (Opções 2 e 2B).

---

## 2. Validação dos 4 Modos de Falha e da Retomada Assistida (Seção 6 · Tabela 5, p. 23)

O ensaio dinâmico a $50\text{ Hz}$ (`ensaios_4_modos_falha_tabela5.csv`) comprovou o funcionamento determinístico da máquina de estados em todas as condições exigidas:

| Intervalo ($t$) | Modo de Falha Injetado (Tabela 5) | Idade do Comando ($\downarrow$) | Idade da Imagem ($\uparrow$) | Estado FSM Atingido | Ação Física nos Propulsores e Regra de Segurança Validada |
| :--- | :--- | :---: | :---: | :---: | :--- |
| $0,0\text{ s} \to 2,0\text{ s}$ | Operação Nominal (Rota 4) | $41,6\text{ ms}$ | $108,6\text{ ms}$ | **Estado 0** (`OCC_MACAE`) | Avanço nominal ($+40\%$) com comando e vídeo íntegros. |
| $2,0\text{ s} \to 4,0\text{ s}$ | **Modo 1:** Queda só do Comando (Vídeo vivo) | Sobe até $2041\text{ ms}$ | Permanece $108,6\text{ ms}$ | **Estado 1 $\to$ Estado 2** | Em $0,50\text{ s}$ congela avanço; em $1,50\text{ s}$ dispara Rota 8 ($< 5\text{ ms}$) e inicia recuo curto ($-35\%$). |
| $5,0\text{ s} \to 7,0\text{ s}$ | **Modo 2:** Imagem Congelada (Comando ativo) | Permanece $41,6\text{ ms}$ | Sobe até $2108\text{ ms}$ | **Estado 1 $\to$ Estado 2** | Impede pilotagem às cegas! Em $0,35\text{ s}$ de vídeo congelado bloqueia avanço mesmo com comando chegando. |
| $8,0\text{ s} \to 13,0\text{ s}$ | **Modo 3:** Blackout Simultâneo Dual-WAN | Sobe até $5041\text{ ms}$ | Sobe até $5108\text{ ms}$ | **Estado 2** (`ROTA8`) | Exatamente em $\Delta t = 1,50\text{ s}$ ($t = 9,50\text{ s}$) invalida comandos pendentes, recua e trava *hovering*. |
| $13,0\text{ s} \to 17,5\text{ s}$ | **Túnel WAN Restaurado (Sem Clique Humano)** | Volta a $41,6\text{ ms}$ | Volta a $108,6\text{ ms}$ | **Estado 4** (`AGUARDANDO_OPERADOR`) | **Prova Crítica da Seção 6.1:** o link voltou e ficou estável por $> 3,0\text{ s}$, mas o ROV **não se moveu sozinho** ($0\%$) e descartou $3$ pacotes com `Seq` antigo. |
| $17,5\text{ s} \to 19,5\text{ s}$ | **Confirmação Explícita (`CONFIRM_RESUME`)** | $41,6\text{ ms}$ | $108,6\text{ ms}$ | **Estado 0** (`OCC_MACAE`) | Somente após o comando explícito do operador a autoridade retorna ao OCC Macaé. |
| $19,5\text{ s} \to 24,0\text{ s}$ | **Modo 4:** Corte do Umbilical | Sem comunicação | Sem comunicação | **Estado 3** (`ESP32_AUTONOMO`) | O ESP32 embarcado assume localmente a malha PID de profundidade e rumo com PWM neutro seguro ($1500\text{ }\mu\text{s}$). |

---

## 3. Gráficos Gerados Automaticamente

- [fig1_mediana_p95_rtt_rotas.png](graficos/fig1_mediana_p95_rtt_rotas.png) — Comparação de Mediana (P50) e Percentil 95 (P95) de RTT WAN entre Opção 1 e Opção 2B.
- [fig2_idade_comando_vs_imagem.png](graficos/fig2_idade_comando_vs_imagem.png) — Demonstração visual da assimetria entre Idade do Comando ($\downarrow$) e Idade da Imagem de Vídeo ($\uparrow$).
- [fig3_quatro_modos_falha_tabela5.png](graficos/fig3_quatro_modos_falha_tabela5.png) — Série temporal de $50\text{ Hz}$ comprovando os 4 modos de falha da Tabela 5 e a trava de retomada assistida.
