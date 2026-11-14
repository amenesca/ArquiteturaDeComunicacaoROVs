# Relatório Técnico de Dimensionamento e Simulação — Opção 2 — Alta Margem e Resiliência Offshore
**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**

> **Escopo Estrutural Respeitado:** Comunicação WAN avaliada entre o **OCC (Macaé-RJ)** e a **interface externa de rede da unidade de superfície (FPSO/RSV)** nas **Rotas 1 a 7** (com **Rota 6-Fibra** e **Rota 6-LEO** tratadas como alternativas independentes). O trecho de **Cabo Umbilical (`Fathom-X` + Switch Local)** pertence ao domínio local de integração (`Topside <-> ROV`), fora do cálculo WAN, garantindo $80\text{ Mbps}$ full-duplex e resposta determinística $< 5\text{ ms}$ na **Rota 8 (Fail-Safe Local de Borda)**.

---

## 1. Arquitetura Física Selecionada por Zona (OPCAO_2)

- **Foco de Engenharia:** Padrão industrial offshore contínuo 24x7 com packet-level bonding (Peplink SpeedFusion Hot Failover < 200 ms + WAN Smoothing), concentradores 10G SFP+ fanless (MikroTik RB5009), antena marítima IP68 (Poynting OMNI-402-5G), Starlink Flat High Performance (IP69K, FOV 140°) e Mini PC Core i5 PREEMPT-RT.
- **Zona 1 — OCC Macaé (Terra):** `MikroTik RB5009UG+S+IN [ARMv8 Quad-Core 1.4 GHz, SFP+ 10G, Fanless]` ($C_{\text{VPN,OCC}} = 850\text{ Mbps}$ WG / $1000\text{ Mbps}$ IPsec, $d_{\text{proc,OCC}} = 0.15\text{ ms}$)
- **Zona 2 — Borda BRS no FPSO (Plataforma):** `MikroTik RB5009UG+S+IN + Starlink Standard Kit (Gen 3)` ($d_{\text{proc,FPSO}} = 0.15\text{ ms}$)
- **Zona 3 — Borda BRS no RSV (Embarcação de Apoio):** `Peplink MAX BR1 Mini (HW3) LTE-A [SpeedFusion Hot Failover + WAN Smoothing]` ($C_{\text{VPN,RSV}} = 75\text{ Mbps}$, $d_{\text{proc,RSV}} = 0.30\text{ ms}$) + `Antena Marítima Oficial Poynting OMNI-402-5G (2x2 MIMO, IP68, Inox 316)` ($G_{\text{sist,RSV}} = +5.2\text{ dBi}$)
- **Terminais Satelitais LEO (RSV e FPSO):** `Starlink Flat High Performance (RSV, IP69K, FOV 140°) + Standard (FPSO)`
- **Zona 4 — Console Topside & Interface Umbilical:** `Kiloview S2 H.265/H.264 Hardware Encoder (Alimentado via PoE+ do TSW202)` + `Mini PC Industrial Fanless x86 (Intel Core i5, 8GB, SSD Ind., Linux PREEMPT-RT)` ($d_{\text{codec}} = 15.0\text{ ms}$) + `Switch Industrial Gerenciável PoE+ Teltonika TSW202 (20 Gbps, Trilho DIN IP30)` + `Par Ponte Blue Robotics Fathom-X (HomePlug AV IEEE 1901)` ($C_{\text{umb}} = 80\text{ Mbps}$, $d_{\text{umbilical}} = 1.52\text{ ms}$)

---

## 2. Matriz Completa de Desempenho das 8 Rotas (OPCAO_2)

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

## 3. Validação de Engenharia de Tráfego, Orçamento de Enlace (20 km) e CPU

1. **Impacto do Encoder Dedicado H.265 (`Kiloview S2`) no Dimensionamento de Upload:**
   - Sem compressão HEVC dedicada (em H.264 bruto), o Cenário Elevado exige **$29,29\text{ Mbps}$** ($21,30 \times 1,10 \times 1,25$), o que **inviabiliza** as Rotas 1, 2, 3, 5, 6-LEO e 7 (limitadas a $15\text{ a }20\text{ Mbps}$ de upload).
   - Com o **Kiloview S2 H.265** ($d_{\text{enc}} = 14,0\text{ ms}$ em ASIC), a demanda cai para **$3,60\text{ Mbps}$ (Reduzido)**, **$8,80\text{ Mbps}$ (Intermediário)** e **$18,20\text{ Mbps}$ (Elevado)**, permitindo que as Rotas 1, 2, 4, 6-Fibra e 6-LEO suportem o Cenário Elevado com folga!
2. **Orçamento de Enlace Rádio 4G/LTE Offshore a $20\text{ km}$ (700 MHz):**
   - $\text{EIRP}_{\text{RSV}} = P_{\text{tx,4G}} (+23.0\text{ dBm}) + G_{\text{sist,RSV}} (+5.2\text{ dBi}) = +28.2\text{ dBm}$
   - $\text{FSPL}_{20\text{km}} = 115.36\text{ dB}$ | Perda por balanço marítimo: $1.5\text{ dB}$
   - Potência recebida na ERB do FPSO: $P_{\text{rx,FPSO}} = -74.66\text{ dBm}$ (**Margem sobre sensibilidade LTE: $+19.34\text{ dB}$ — VALIDADO**)
3. **Folga de Processamento (Carga de CPU no Cenário Elevado de $18,20\text{ Mbps}$):**
   - Roteador OCC/FPSO: **`2.14%`** | Gateway SD-WAN RSV: **`12.0%`** | Computador de Borda Topside: **`4.5%`**

---

## 4. Lista de Materiais (BOM) e Orçamento Auditado — OPCAO_2

| Item | Equipamento Selecionado | Zona de Instalação | Qtd. | Preço Unit. | Subtotal | Faixa de Mercado Observada |
| :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| **1** | Roteador Concentrador MikroTik RB5009UG+S+IN (10G SFP+ / VPN 1 Gbps) | Zona 1 (1x OCC Macaé) + Zona 2 (1x FPSO) | 2 | R\$ 1,450.00 | **R\$ 2,900.00** | R\$ 1.450,00 a R\$ 2.167,49 |
| **2** | Gateway Marítimo SD-WAN Peplink MAX BR1 Mini (HW3) LTE-A | Zona 3 (RSV - Navio de Apoio) | 1 | R\$ 3,300.00 | **R\$ 3,300.00** | R\$ 3.100,00 a R\$ 4.200,00 |
| **3** | Antena Marítima Oficial Poynting OMNI-402-5G (2x2 MIMO IP68) | Zona 3 (Mastro do RSV) | 1 | R\$ 2,796.00 | **R\$ 2,796.00** | R\$ 2.650,00 a R\$ 3.400,00 |
| **4** | Terminal Starlink Flat High Performance (RSV) + Starlink Standard (FPSO) | Zona 3 (1x RSV HP) + Zona 2 (1x FPSO Std) | 2 | R\$ 8,350.00 | **R\$ 16,700.00** | R\$ 15.299,00 a R\$ 18.900,00 (Op2B c/ 2x Std: R\$ 4.400,00) |
| **5A** | Encoder de Vídeo Dedicado Kiloview S2 (H.265/H.264 Hardware) | Zona 4 (Console Topside Superfície) | 1 | R\$ 3,167.00 | **R\$ 3,167.00** | R\$ 2.950,00 a R\$ 3.590,00 |
| **5B** | Mini PC Industrial Fanless x86 (Core i5, 8GB, SSD, Linux PREEMPT-RT) | Zona 4 (Console Topside Superfície) | 1 | R\$ 2,100.00 | **R\$ 2,100.00** | R\$ 1.950,00 a R\$ 2.600,00 |
| **6** | Ponte Ethernet Umbilical Blue Robotics Fathom-X (Par) | Zona 4 (1x Topside + 1x Garrafa ROV) | 1 | R\$ 950.00 | **R\$ 950.00** | R\$ 850,00 a R\$ 1.150,00 |
| **7** | Switch Industrial Gerenciável PoE+ Teltonika TSW202 (Trilho DIN) | Zona 4 (Console Topside Superfície) | 1 | R\$ 950.00 | **R\$ 950.00** | R\$ 900,00 a R\$ 1.350,00 |
| **—** | **TOTAL CAPEX PADRONIZADO (8 ROTAS SIMULTÂNEAS)** | **4 Zonas Físicas Cobertas** | **—** | **—** | **R\$ 32,863.00** | **Variante Otimizada: R\$ 20,563.00** |

- **OPEX Mensal Estimado (Conectividade LEO + 4G/5G Costeiro + Backhaul OCC):** `R$ 1,530.00/mês` a `R$ 8,600.00/mês`.
