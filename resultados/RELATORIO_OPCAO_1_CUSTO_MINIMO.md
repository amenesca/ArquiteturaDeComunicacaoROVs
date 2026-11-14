# Relatório Técnico de Dimensionamento e Simulação — Opção 1 — Custo Mínimo Viável com Encoder Dedicado
**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**

> **Escopo Estrutural Respeitado:** Comunicação WAN avaliada entre o **OCC (Macaé-RJ)** e a **interface externa de rede da unidade de superfície (FPSO/RSV)** nas **Rotas 1 a 7** (com **Rota 6-Fibra** e **Rota 6-LEO** tratadas como alternativas independentes). O trecho de **Cabo Umbilical (`Fathom-X` + Switch Local)** pertence ao domínio local de integração (`Topside <-> ROV`), fora do cálculo WAN, garantindo $80\text{ Mbps}$ full-duplex e resposta determinística $< 5\text{ ms}$ na **Rota 8 (Fail-Safe Local de Borda)**.

---

## 1. Arquitetura Física Selecionada por Zona (OPCAO_1)

- **Foco de Engenharia:** Minimização do CAPEX (R\$ 12.882,00 p/ 8 rotas simultâneas) mantendo compressão H.265 em hardware (Kiloview S2), WebRTC Zero-Copy (Raspberry Pi 4), roteadores SFP com IPsec HW (MikroTik hEX S) e gateway celular Cat 6 (Teltonika RUTX11).
- **Zona 1 — OCC Macaé (Terra):** `MikroTik hEX S (RB760iGS) [MT7621A Dual-Core 880 MHz, SFP 1.25G]` ($C_{\text{VPN,OCC}} = 200\text{ Mbps}$ WG / $470\text{ Mbps}$ IPsec, $d_{\text{proc,OCC}} = 0.40\text{ ms}$)
- **Zona 2 — Borda BRS no FPSO (Plataforma):** `MikroTik hEX S (RB760iGS) + Starlink Standard Kit (Gen 3)` ($d_{\text{proc,FPSO}} = 0.40\text{ ms}$)
- **Zona 3 — Borda BRS no RSV (Embarcação de Apoio):** `Teltonika RUTX11 (LTE Cat 6 2xCA 300/50 Mbps, Dual-SIM, RutOS PBR)` ($C_{\text{VPN,RSV}} = 100\text{ Mbps}$, $d_{\text{proc,RSV}} = 0.60\text{ ms}$) + `Par Antenas Omni Outdoor MIMO 2x2 (7 dBi, IP67) + Cabos LMR-400` ($G_{\text{sist,RSV}} = +4.8\text{ dBi}$)
- **Terminais Satelitais LEO (RSV e FPSO):** `2x Starlink Standard Kit (Gen 3 / V4) em Modo Bypass (IP67, FOV 110°)`
- **Zona 4 — Console Topside & Interface Umbilical:** `Kiloview S2 H.265/H.264 Hardware Encoder (Chip ASIC dedicado)` + `Raspberry Pi 4 Model B (4GB RAM, ARM Cortex-A72 Quad-Core 1.8 GHz)` ($d_{\text{codec}} = 17.0\text{ ms}$) + `Switch Gigabit Gerenciável L2 TP-Link TL-SG105E (ou MikroTik RB260GS)` + `Par Ponte Blue Robotics Fathom-X (HomePlug AV IEEE 1901)` ($C_{\text{umb}} = 80\text{ Mbps}$, $d_{\text{umbilical}} = 1.55\text{ ms}$)

---

## 2. Matriz Completa de Desempenho das 8 Rotas (OPCAO_1)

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

## 3. Validação de Engenharia de Tráfego, Orçamento de Enlace (20 km) e CPU

1. **Impacto do Encoder Dedicado H.265 (`Kiloview S2`) no Dimensionamento de Upload:**
   - Sem compressão HEVC dedicada (em H.264 bruto), o Cenário Elevado exige **$29,29\text{ Mbps}$** ($21,30 \times 1,10 \times 1,25$), o que **inviabiliza** as Rotas 1, 2, 3, 5, 6-LEO e 7 (limitadas a $15\text{ a }20\text{ Mbps}$ de upload).
   - Com o **Kiloview S2 H.265** ($d_{\text{enc}} = 14,0\text{ ms}$ em ASIC), a demanda cai para **$3,60\text{ Mbps}$ (Reduzido)**, **$8,80\text{ Mbps}$ (Intermediário)** e **$18,20\text{ Mbps}$ (Elevado)**, permitindo que as Rotas 1, 2, 4, 6-Fibra e 6-LEO suportem o Cenário Elevado com folga!
2. **Orçamento de Enlace Rádio 4G/LTE Offshore a $20\text{ km}$ (700 MHz):**
   - $\text{EIRP}_{\text{RSV}} = P_{\text{tx,4G}} (+23.0\text{ dBm}) + G_{\text{sist,RSV}} (+4.8\text{ dBi}) = +27.8\text{ dBm}$
   - $\text{FSPL}_{20\text{km}} = 115.36\text{ dB}$ | Perda por balanço marítimo: $4.2\text{ dB}$
   - Potência recebida na ERB do FPSO: $P_{\text{rx,FPSO}} = -77.76\text{ dBm}$ (**Margem sobre sensibilidade LTE: $+16.24\text{ dB}$ — VALIDADO**)
3. **Folga de Processamento (Carga de CPU no Cenário Elevado de $18,20\text{ Mbps}$):**
   - Roteador OCC/FPSO: **`9.10%`** | Gateway SD-WAN RSV: **`18.2%`** | Computador de Borda Topside: **`10.0%`**

---

## 4. Lista de Materiais (BOM) e Orçamento Auditado — OPCAO_1

| Item | Equipamento Selecionado | Zona de Instalação | Qtd. | Preço Unit. | Subtotal | Faixa de Mercado Observada |
| :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| **1** | Roteador MikroTik hEX S (RB760iGS) (VPN/Firewall/QoS/SFP) | Zona 1 (1x OCC Macaé) + Zona 2 (1x FPSO) | 2 | R\$ 460.00 | **R\$ 920.00** | R\$ 449,90 a R\$ 799,00 |
| **2** | Gateway Industrial 4G Cat 6 + SD-WAN Teltonika RUTX11 | Zona 3 (RSV - Navio de Apoio) | 1 | R\$ 1,985.00 | **R\$ 1,985.00** | R\$ 1.985,00 a R\$ 3.052,06 |
| **3** | Conjunto Antenas Outdoor MIMO 4G 7 dBi + Cabos LMR-400 | Zona 3 (Mastro do RSV) | 1 | R\$ 680.00 | **R\$ 680.00** | R\$ 550,00 a R\$ 820,00 |
| **4** | Terminal Satelital LEO Starlink Standard Kit (Gen 3 / V4) | Zona 3 (1x RSV) + Zona 2 (1x FPSO) | 2 | R\$ 2,200.00 | **R\$ 4,400.00** | R\$ 1.499,00 a R\$ 2.400,00 |
| **5A** | Encoder de Vídeo Dedicado Kiloview S2 (H.265/H.264 Hardware) | Zona 4 (Console Topside Superfície) | 1 | R\$ 3,167.00 | **R\$ 3,167.00** | R\$ 2.950,00 a R\$ 3.590,00 |
| **5B** | Computador de Borda Raspberry Pi 4 Model B (4GB) | Zona 4 (Console Topside Superfície) | 1 | R\$ 560.00 | **R\$ 560.00** | R\$ 470,00 a R\$ 1.109,00 |
| **6** | Ponte Ethernet Umbilical Blue Robotics Fathom-X (Par) | Zona 4 (1x Topside + 1x Garrafa ROV) | 1 | R\$ 950.00 | **R\$ 950.00** | R\$ 850,00 a R\$ 1.150,00 |
| **7** | Switch Gigabit Gerenciável 5 Portas TP-Link TL-SG105E / RB260GS | Zona 4 (Console Topside Superfície) | 1 | R\$ 220.00 | **R\$ 220.00** | R\$ 144,90 a R\$ 249,00 |
| **—** | **TOTAL CAPEX PADRONIZADO (8 ROTAS SIMULTÂNEAS)** | **4 Zonas Físicas Cobertas** | **—** | **—** | **R\$ 12,882.00** | **Variante Otimizada: R\$ 10,682.00** |

- **OPEX Mensal Estimado (Conectividade LEO + 4G/5G Costeiro + Backhaul OCC):** `R$ 589.00/mês` a `R$ 2,080.00/mês`.
