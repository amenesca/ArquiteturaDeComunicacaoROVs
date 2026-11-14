# Relatório Consolidado de Dimensionamento Físico e Validação — Opção 1 vs. Opção 2
**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**

> **Rastreabilidade Metodológica:** Este relatório consolida os cálculos de engenharia das **8 Rotas** do Desafio D01 pautados nas escolhas reais de hardware da **Opção 1 (Custo Mínimo Viável com Encoder Dedicado — R\$ 12.882,00)** e da **Opção 2 (Alta Margem e Resiliência Offshore — R\$ 32.863,00 / Opção 2B: R\$ 20.563,00)**, preservando integralmente o escopo estrutural definido em `Doc_Hackeis.pdf`.

---

## 1. Matriz de Dados e Variáveis Físicas de Dimensionamento (Opção 1 vs. Opção 2)

| Símbolo | Variável de Dimensionamento | Valor na Opção 1 (Custo Mínimo) | Valor na Opção 2 (Alta Resiliência) | Unidade | Referência Técnica / Equipamento Físico |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `MTU_WAN` | MTU Padrão da Interface Ethernet/WAN | **1500** | **1500** | bytes | Quadro Ethernet IEEE 802.3 (Todas as interfaces GbE/SFP) |
| `O_WG` | Overhead do Túnel VPN WireGuard (IPv4) | **60 (MTU útil = 1420)** | **60 (MTU útil = 1420)** | bytes/pacote | MikroTik RouterOS v7 / Teltonika RutOS (~4,2% overhead) |
| `O_IPsec` | Overhead do Túnel VPN IPsec / SpeedFusion | **73 a 80 (MTU = 1400)** | **76 a 84 (MTU = 1400)** | bytes/pacote | IPsec AES-GCM (hEX S) vs. SpeedFusion AES-256 (Peplink BR1) |
| `d_proc,OCC` | Atraso de Processamento + QoS no Roteador OCC | **0.40** | **0.15** | ms | MikroTik hEX S (880 MHz) vs. RB5009UG+S+IN (1.4 GHz Quad-Core) |
| `d_proc,FPSO` | Atraso de Processamento no Roteador FPSO | **0.40** | **0.15** | ms | Aplicável nas Rotas 1, 3, 4, 5 e 6 (hEX S vs. RB5009) |
| `d_proc,RSV` | Atraso de Processamento + SD-WAN no Gateway RSV | **0.60** | **0.30** | ms | Teltonika RUTX11 vs. Peplink MAX BR1 Mini (HW3) |
| `d_umbilical` | Atraso de Comutação Local + Ponte Fathom-X | **1.55 (0,05 + 1,50)** | **1.52 (0,02 + 1,50)** | ms | Switch (TL-SG105E vs. TSW202) + Par Fathom-X (Fora da WAN) |
| `d_codec` | Atraso Total Codificação H.265 + Empacotamento WebRTC | **17.0 (14,0 HW + 3,0 Pi4)** | **15.0 (14,0 HW + 1,0 x86)** | ms | Kiloview S2 ASIC (14 ms) + Raspberry Pi 4 vs. Mini PC Core i5 |
| `C_umb` | Capacidade Máxima Real do Umbilical (Fathom-X) | **80.0** | **80.0** | Mbps | Blue Robotics Fathom-X HomePlug AV Full-Duplex até 300 m |
| `C_VPN,RSV` | Capacidade VPN Sustentada no Gateway do RSV | **100.0 (RUTX11 WG)** | **75.0 (BR1 SpeedFusion)** | Mbps | Throughput criptográfico real no navio de apoio |
| `C_VPN,OCC` | Capacidade VPN Sustentada no Concentrador OCC | **200.0 WG / 470 IPsec** | **850.0 WG / >1000 IPsec** | Mbps | MikroTik hEX S vs. MikroTik RB5009UG+S+IN em Macaé |
| `D_up,red` | Demanda de Upload — Cenário Reduzido (H.265 vs H.264) | **3.60 (Ref. H.264: 5,23)** | **3.60 (Ref. H.264: 5,23)** | Mbps | Já inclui Overhead O = 10% e Margem M = 25% (fator 1,375) |
| `D_up,int` | Demanda de Upload — Cenário Intermediário (H.265 vs H.264) | **8.80 (Ref. H.264: 13,20)** | **8.80 (Ref. H.264: 13,20)** | Mbps | Já inclui Overhead O = 10% e Margem M = 25% (fator 1,375) |
| `D_up,elev` | Demanda de Upload — Cenário Elevado (H.265 vs H.264) | **18.20 (Ref. H.264: 29,29)** | **18.20 (Ref. H.264: 29,29)** | Mbps | Kiloview S2 H.265 viabiliza Cenário Elevado em links de 20 Mbps |
| `D_down` | Demanda de Download — Comandos + Sinalização | **0.6875 (Reserva: 1,50)** | **0.6875 (Reserva: 1,50)** | Mbps | Fila prioritária estrita DSCP 46 (EF) em UDP |
| `P_tx,4G` | Potência de Transmissão do Modem 4G no RSV | **+23.0 (200 mW)** | **+23.0 (200 mW)** | dBm | Potência padrão 3GPP LTE Power Class 3 |
| `G_sist,RSV` | Ganho Líquido do Sistema Radiante no RSV | **+4.8** | **+5.2 (Estabilizado IP68)** | dBi | Antena Omni 7 dBi + LMR-400 vs. Poynting OMNI-402-5G |
| `Margem_SINR_20km` | Margem de Recepção 4G/LTE a 20 km do FPSO (700 MHz) | **+16.2 dB (P_rx = -77.8 dBm)** | **+19.3 dB (P_rx = -74.7 dBm)** | dB | Orçamento de enlace (Link Budget FSPL = 115,4 dB a 20 km) |
| `t_failover` | Tempo de Detecção e Comutação WAN (Failover) | **1.5 a 2.5** | **0.20 a 0.50 (Hot Failover)** | segundos | Detecção Ping/BFD (RUTX11) vs. SpeedFusion Sub-Second (BR1) |
| `t_watchdog` | Tempo de Acionamento do Watchdog Local (Rota 8) | **1.50** | **1.50** | segundos | Dispara Auto-Depth / Auto-Heading local (< 5 ms) |
| `U_CPU,elev` | Carga de CPU no Cenário Elevado (18,20 Mbps H.265) | **OCC: 9.1% | RSV: 18.2% | Pi4: 10.0%** | **OCC: 2.14% | RSV: 12.0% | MiniPC: 4.5%** | % | Kiloview S2 retira 90% da carga de vídeo da CPU de borda |
| `CAPEX_Total` | Investimento Inicial de Hardware (Cobertura 8 Rotas) | **R\$ 12,882.00 (1x LEO: R\$ 10,682.00)** | **R\$ 32,863.00 (Op2B: R\$ 20,563.00)** | R\$ (BRL) | Soma auditada dos 7 subsistemas (Seções 4.2, 5.2 e 9.2) |

---

## 2. Matriz de Resultados das 8 Rotas — OPÇÃO 1 (hEX S + Teltonika RUTX11 + Starlink Std + Kiloview S2 + Pi 4)

| Rota | Escopo | $D_{\downarrow}$ WAN | $D_{\uparrow}$ WAN | $\text{RTT}_{\text{WAN}}$ (Ref.) | $d_{\text{proc,HW}}$ | Cap. $\downarrow / \uparrow$ | H.264 Elev. ($29,29$) | H.265 Elev. ($18,20$) | BDP H.264 / H.265 | Jitter | Perda (Cmd) | Disp. ($T_{\text{down}}$) | $t_{\text{failover}}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Rota 1** | WAN | 30.0 ms | 30.0 ms | **60.0 ms** (60 ms) | 2.80 ms | 20/20 Mbps | Não atende | **Atende** | 99 / 66 kB | 8.0 ms | 0.3% (0.3%) | 99.7% (2.16h) | 2.50 s |
| **Rota 2** | WAN | 55.0 ms | 60.0 ms | **115.0 ms** (115 ms) | 2.00 ms | 100/20 Mbps | Não atende | **Atende** | 190 / 126 kB | 18.0 ms | 0.8% (0.8%) | 99.5% (3.6h) | 2.50 s |
| **Rota 3** | WAN | 70.0 ms | 75.0 ms | **145.0 ms** (145 ms) | 2.80 ms | 80/15 Mbps | Não atende | **Não atende** | 239 / 160 kB | 22.0 ms | 1.0% (1.0%) | 99.3% (5.04h) | 2.50 s |
| **Rota 4** | WAN | 40.0 ms | 90.0 ms | **130.0 ms** (130 ms) | 2.80 ms | 30/50 Mbps | Atende | **Atende** | 214 / 143 kB | 15.0 ms | 0.7% (0.7%) | 99.4% (4.32h) | 2.50 s |
| **Rota 5** | WAN | 85.0 ms | 45.0 ms | **130.0 ms** (130 ms) | 2.80 ms | 80/15 Mbps | Não atende | **Não atende** | 214 / 143 kB | 20.0 ms | 0.8% (0.8%) | 99.2% (5.76h) | 2.50 s |
| **Rota 6-Fibra** | WAN | 20.0 ms | 20.0 ms | **40.0 ms** (40 ms) | 1.60 ms | 100/100 Mbps | Atende | **Atende** | 66 / 44 kB | 5.0 ms | 0.2% (0.2%) | 99.8% (1.44h) | 1.50 s |
| **Rota 6-LEO** | WAN | 60.0 ms | 65.0 ms | **125.0 ms** (125 ms) | 1.60 ms | 100/20 Mbps | Não atende | **Atende** | 206 / 138 kB | 18.0 ms | 0.8% (0.8%) | 99.5% (3.6h) | 2.50 s |
| **Rota 7** | WAN | 35.0 ms | 40.0 ms | **75.0 ms** (75 ms) | 2.00 ms | 40/15 Mbps | Não atende | **Não atende** | 124 / 82 kB | 12.0 ms | 0.6% (0.6%) | 99.0% (7.2h) | 2.50 s |
| **Rota 8** | Local Borda | N/A | N/A | **Local: 3.55 ms** (< 5 ms) | 0.55 ms | 80/80 Mbps | N/A | **Sim (Local)** | N/A | 0.2 ms | 0.01% | 99.95% (0.36h) | Watchdog 1.50s |

---

## 3. Matriz de Resultados das 8 Rotas — OPÇÃO 2 (RB5009 + Peplink BR1 Mini SpeedFusion + Poynting IP68 + Starlink HP + Mini PC i5)

| Rota | Escopo | $D_{\downarrow}$ WAN | $D_{\uparrow}$ WAN | $\text{RTT}_{\text{WAN}}$ (Ref.) | $d_{\text{proc,HW}}$ | Cap. $\downarrow / \uparrow$ | H.264 Elev. ($29,29$) | H.265 Elev. ($18,20$) | BDP H.264 / H.265 | Jitter | Perda (Cmd) | Disp. ($T_{\text{down}}$) | $t_{\text{failover}}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Rota 1** | WAN | 27.5 ms | 27.5 ms | **55.0 ms** (60 ms) | 1.20 ms | 20/20 Mbps | Não atende | **Atende** | 99 / 60 kB | 5.8 ms | 0.2% (0.0024%) | 99.92% (0.58h) | 0.25 s |
| **Rota 2** | WAN | 44.0 ms | 48.0 ms | **92.0 ms** (115 ms) | 0.90 ms | 75/35 Mbps | Atende | **Atende** | 190 / 101 kB | 13.0 ms | 0.52% (0.0024%) | 99.75% (1.8h) | 0.25 s |
| **Rota 3** | WAN | 67.5 ms | 72.5 ms | **140.0 ms** (145 ms) | 1.20 ms | 75/18 Mbps | Não atende | **Não atende** | 239 / 154 kB | 15.8 ms | 0.65% (0.0024%) | 99.55% (3.24h) | 0.25 s |
| **Rota 4** | WAN | 37.5 ms | 75.5 ms | **113.0 ms** (130 ms) | 1.20 ms | 30/50 Mbps | Atende | **Atende** | 214 / 124 kB | 10.8 ms | 0.45% (0.0024%) | 99.65% (2.52h) | 0.25 s |
| **Rota 5** | WAN | 71.5 ms | 42.5 ms | **114.0 ms** (130 ms) | 1.20 ms | 75/20 Mbps | Não atende | **Atende** | 214 / 125 kB | 14.4 ms | 0.52% (0.0024%) | 99.45% (3.96h) | 0.25 s |
| **Rota 6-Fibra** | WAN | 19.0 ms | 19.0 ms | **38.0 ms** (40 ms) | 0.60 ms | 100/100 Mbps | Atende | **Atende** | 66 / 42 kB | 3.6 ms | 0.13% (0.13%) | 99.92% (0.58h) | 0.50 s |
| **Rota 6-LEO** | WAN | 60.0 ms | 65.0 ms | **125.0 ms** (125 ms) | 0.60 ms | 100/20 Mbps | Não atende | **Atende** | 206 / 138 kB | 13.0 ms | 0.52% (0.52%) | 99.75% (1.8h) | 0.50 s |
| **Rota 7** | WAN | 35.0 ms | 40.0 ms | **75.0 ms** (75 ms) | 0.90 ms | 40/15 Mbps | Não atende | **Não atende** | 124 / 82 kB | 8.6 ms | 0.39% (0.0024%) | 99.25% (5.4h) | 0.25 s |
| **Rota 8** | Local Borda | N/A | N/A | **Local: 3.24 ms** (< 5 ms) | 0.24 ms | 80/80 Mbps | N/A | **Sim (Local)** | N/A | 0.2 ms | 0.01% | 99.95% (0.36h) | Watchdog 1.50s |

---

## 4. Bancada de Emulação de Pacotes em Sockets Reais (UDP DSCP 46 EF + Seq/Timestamp)

- **Marcação QoS DiffServ no Socket UDP:** `DSCP 46 (EF / IP_TOS 0xB8)`
- **Total de Datagramas de Controle Testados:** `80` pacotes com validação de *Sequence Number* e *Timestamp* (0% de perda)
- **Rota 1 na Opção 1 (hEX S + RUTX11):** RTT médio medido = `59.51 ms` | Jitter médio ($J$ RFC 3393) = `0.007 ms`
- **Rota 1 na Opção 2 (RB5009 + Peplink BR1):** RTT médio medido = `52.1 ms` | Jitter médio ($J$ RFC 3393) = `0.016 ms`
