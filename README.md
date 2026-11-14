# Arquitetura de Comunicação e Dimensionamento Físico para Operação Remota de ROVs — Desafio 1 (D01)
**HackIES 2026 · BRS Robótica Submarina**

Este repositório implementa o **Programa de Dimensionamento Físico, Equacionamento Matemático e Simulação de Rede** para a operação remota de veículos subaquáticos (ROVs) da BRS Robótica Submarina a partir do **Centro de Controle em Terra (OCC) em Macaé–RJ**, fundamentado nos estudos consolidados no NotebookLM (*"Operação Remota de ROVs"* / conversa *"Dimensionamento OCC-ROV: Equipamentos e Documentação"*, *"Doc_Hackeis.pdf"* e *"Estudo de Seleção, Especificação e Dimensionamento de Hardware"*).

---

## 1. Escopo Estrutural Escolhido (Fronteiras e Convenções)

Em estrita observância à modelagem estrutural definida pela equipe:

1. **Delimitação da Fronteira WAN (Rotas 1 a 7):**
   - A análise de rede de longa distância (WAN) abrange o caminho entre o **OCC (Macaé–RJ)** e a **interface externa de rede da unidade de superfície (`FPSO` e/ou `Navio RSV`)**.
   - **Convenção de direção dos fluxos:**
     - **Download / Descida ($\downarrow$):** $\text{OCC (Macaé)} \rightarrow \text{Unidade de Superfície (FPSO/RSV)}$ (transporte prioritário de comandos de pilotagem, pulso de *heartbeat* e solicitações de telemetria).
     - **Upload / Subida ($\uparrow$):** $\text{Unidade de Superfície (FPSO/RSV)} \rightarrow \text{OCC (Macaé)}$ (transporte contínuo de vídeo das câmeras, sonar, telemetria de sensores e arquivos de registro/logs).
2. **Segmento Local $\text{Topside} \leftrightarrow \text{ROV}$ pelo Cabo Umbilical (Fora do Cálculo WAN):**
   - O trecho físico entre o console de superfície e o veículo submerso — operado pela ponte Ethernet **Blue Robotics Fathom-X (HomePlug AV / IEEE 1901)** em conjunto com o switch gerenciável local — é tratado como **interface operacional / contexto de integração local**.
   - Suas variáveis ($C_{\text{umb}} = 80,0\text{ Mbps}$ e $d_{\text{umbilical}} = 1,55\text{ ms}$ na Opção 1 ou $1,52\text{ ms}$ na Opção 2) são calculadas e auditadas separadamente para comprovar ausência de gargalo local e baixa latência, mas **não são somadas indevidamente ao RTT nem à capacidade das rotas WAN (Rotas 1 a 7)**.
3. **Rota 6 Discriminada em Duas Alternativas Independentes (`6-Fibra` e `6-LEO`):**
   - Na operação lançada diretamente do convés do FPSO (sem navio RSV), avaliam-se separadamente a **Rota 6-Fibra** ($\text{OCC} \leftrightarrow \text{Fibra Submarina} \leftrightarrow \text{FPSO}$, $\text{RTT} = 40\text{ ms}$) e a **Rota 6-LEO** ($\text{OCC} \leftrightarrow \text{Starlink no FPSO}$, $\text{RTT} = 125\text{ ms}$). Os dois meios nunca são somados como se estivessem em série.
4. **Rota 8 (Fail-Safe Local de Borda — Fora da Matriz WAN):**
   - Representa a perda total dos enlaces WAN com a terra. Não possui RTT WAN (`N/A` na matriz WAN); é avaliada pelo **tempo de acionamento do Watchdog** ($t_{\text{watchdog}} = 1,50\text{ s}$) e pelo **tempo de resposta em malha fechada local** ($d_{\text{local,R8}} < 5\text{ ms}$ entre o computador de borda e o ROV via `Fathom-X`).

---

## 2. Arquitetura Física de Hardware: Opção 1 vs. Opção 2 (4 Zonas Físicas)

Para cobrir simultaneamente todas as 8 rotas sem reconfiguração manual de cabos, os equipamentos são distribuídos em **4 Zonas Físicas**:
- **Zona 1 (OCC Macaé):** Concentrador VPN, Firewall *stateful* e fila prioritária QoS DiffServ (`DSCP 46 EF`).
- **Zona 2 (Borda BRS no FPSO):** Nó de retransmissão (*relay*) fibra/satélite $\leftrightarrow$ ERB 4G/LTE nas Rotas 1, 3, 4 e 5, e console direto na Rota 6.
- **Zona 3 (Borda BRS no Navio RSV):** Gateway celular 4G/5G com agregação de portadoras + controladora SD-WAN + sistema radiante marítimo ($20\text{ km}$) + terminal LEO.
- **Zona 4 (Console Topside $\leftrightarrow$ ROV):** Encoder de vídeo H.265 em hardware (ASIC) + computador de borda (empacotamento WebRTC *zero-copy* e *Watchdog/Fail-Safe* da Rota 8) + switch gerenciável L2/L3 + par de pontes umbilicais `Fathom-X`.

| Zona / Subsistema | **Opção 1 — Custo Mínimo Viável com Encoder Dedicado** | **Opção 2 — Alta Margem e Resiliência Offshore** |
| :--- | :--- | :--- |
| **Zonas 1 e 2: Roteadores OCC e FPSO** ($2\times$ un.) | **MikroTik hEX S (`RB760iGS`)** — Dual-Core $880\text{ MHz}$, SFP $1,25\text{ Gbps}$, $\approx 200\text{ Mbps}$ WG / $470\text{ Mbps}$ IPsec HW ($\text{R\$ } 920,00$) | **MikroTik `RB5009UG+S+IN`** — Quad-Core ARMv8 $1,4\text{ GHz}$, SFP+ $10\text{ Gbps}$, chassi metálico *fanless*, $\approx 850\text{ Mbps}$ WG / $>1\text{ Gbps}$ IPsec ($\text{R\$ } 2.900,00$) |
| **Zona 3: Gateway Celular + SD-WAN no RSV** ($1\times$ un.) | **Teltonika `RUTX11`** *(ou `RUTX50` 5G)* — LTE Cat 6 ($2\times\text{CA}$, $300/50\text{ Mbps}$), Dual-SIM, $4\times$ GbE, RutOS PBR, $100\text{ Mbps}$ WG ($\text{R\$ } 1.985,00$) | **Peplink `MAX BR1 Mini (HW3)`** — LTE-A Cat 6/7 Dual-SIM, certificação marítima IEC 60945, **SpeedFusion Hot Failover ($<200\text{ ms}$)** e **WAN Smoothing** ($\text{R\$ } 3.300,00$) |
| **Zona 3: Sistema Radiante 4G ($20\text{ km}$)** ($1\times$ conj.) | **Par Antenas Omni Outdoor MIMO $2\times 2$ ($7\text{ dBi}$, IP67) + Cabos LMR-400** ($G_{\text{sist,RSV}} = +4,8\text{ dBi}$) ($\text{R\$ } 680,00$) | **Antena Marítima Oficial Poynting `OMNI-402-5G`** ($2\times 2$ MIMO, $410\text{–}4200\text{ MHz}$, **IP68**, inox 316, $G_{\text{sist,RSV}} = +5,2\text{ dBi}$) ($\text{R\$ } 2.796,00$) |
| **Zonas 2 e 3: Terminais Satelitais LEO** ($2\times$ kits) | **$2\times$ Starlink Standard Kit (Gen 3 / V4)** em Modo *Bypass* ($100/20\text{ Mbps}$, IP67, FOV $110^{\circ}$) ($\text{R\$ } 4.400,00$) | **$1\times$ Starlink Flat High Performance** no RSV ($150/35\text{ Mbps}$, **IP69K**, FOV $140^{\circ}$) + **$1\times$ Starlink Standard** no FPSO ($\text{R\$ } 16.700,00$) |
| **Zona 4: Encoder de Vídeo H.265** ($1\times$ un.) | **Kiloview `S2` H.265/H.264 Encoder** — Chip ASIC dedicado ($d_{\text{enc}} = 14\text{ ms}$, reduz banda em $>40\%$) ($\text{R\$ } 3.167,00$) | **Kiloview `S2` H.265/H.264 Encoder** — Chip ASIC dedicado ($d_{\text{enc}} = 14\text{ ms}$, alimentado via PoE+ do switch) ($\text{R\$ } 3.167,00$) |
| **Zona 4: Computador de Borda Topside** ($1\times$ un.) | **Raspberry Pi 4 Model B (4GB)** — WebRTC *Zero-Copy* ($3\text{ ms}$) + Watchdog/Fail-Safe Rota 8 ($\text{R\$ } 560,00$) | **Mini PC Industrial Fanless x86 (Core i5)** — $2\times$ GbE Intel, SSD Industrial, Kernel Linux *PREEMPT-RT* ($1\text{ ms}$) ($\text{R\$ } 2.100,00$) |
| **Zona 4: Ponte Umbilical + Switch Local** ($1\times$ conj.) | **Par Blue Robotics `Fathom-X`** ($80\text{ Mbps}$, $1,50\text{ ms}$) + **Switch Gerenciável `TL-SG105E` / `RB260GS`** ($0,05\text{ ms}$) ($\text{R\$ } 1.170,00$) | **Par Blue Robotics `Fathom-X`** ($80\text{ Mbps}$, $1,50\text{ ms}$) + **Switch Industrial PoE+ Teltonika `TSW202`** ($0,02\text{ ms}$) ($\text{R\$ } 1.900,00$) |
| **CAPEX TOTAL (8 Rotas Simultâneas)** | **$\text{R\$ } 12.882,00$** *(ou $\text{R\$ } 10.682,00$ c/ $1\times$ kit LEO)* | **$\text{R\$ } 32.863,00$** *(ou **Opção 2B: $\text{R\$ } 20.563,00$** c/ $2\times$ LEO Std)* |

---

## 3. Fórmulas Matemáticas Utilizadas e Variáveis Atreladas

Todas as equações abaixo estão implementadas em [`simulador_rov.py`](./simulador_rov.py) e auditadas nos arquivos CSV/JSON gerados em `resultados/dados/`.

### 3.1. Equação de Banda Dimensionada ($R_{\text{dim}}$) e Fator de Compressão H.265
Para dimensionar a largura de banda necessária separadamente no sentido de subida ($\text{Upload } \uparrow$) e de descida ($\text{Download } \downarrow$), soma-se a taxa base de todos os fluxos simultâneos ($\sum R_j$) e aplicam-se os fatores de *overhead* de protocolo ($O$) e margem operacional ($M$):

$$R_{\text{dim}} = \left(\sum_{j=1}^{k} R_j\right) \times (1 + O) \times (1 + M)$$

- **Variáveis atreladas:**
  - $R_j$: taxa bruta do $j$-ésimo fluxo de aplicação ($\text{Mbps}$):
    - *Fluxos de Upload (H.264 de referência):* Vídeo principal ($3,0\text{ Mbps}$ no reduzido; $8,0\text{ Mbps}$ no intermediário; $18,0\text{ Mbps}$ no elevado) + Sonar ($0,5 / 1,0 / 2,0\text{ Mbps}$) + Telemetria auxiliar ($0,2 / 0,4 / 0,8\text{ Mbps}$) + Logs/outros ($0,1 / 0,2 / 0,5\text{ Mbps}$) $\implies R_{\text{base,up}} \in \{3,80;\; 9,60;\; 21,30\}\text{ Mbps}$.
    - *Fluxos de Download:* Comandos/controle ($0,25\text{ Mbps}$) + Telemetria solicitada ($0,10\text{ Mbps}$) + Sinalização ($0,15\text{ Mbps}$) $\implies R_{\text{base,down}} = 0,50\text{ Mbps}$.
  - $O = 0,10$ ($10\%$): reserva percentual para cabeçalhos de transporte/rede/túnel (RTP/UDP/TCP/IP/WireGuard).
  - $M = 0,25$ ($25\%$): margem operacional para absorver rajadas temporárias (*bursts*) de quadros-chave (*I-frames*) e crescimento, resultando no multiplicador $(1 + 0,10) \times (1 + 0,25) = 1,375$.
  - $D_{\text{up,H264}}$: demanda de upload sem compressão HEVC dedicada:
    - Reduzido: $3,80 \times 1,375 = \mathbf{5,23\text{ Mbps}}$
    - Intermediário: $9,60 \times 1,375 = \mathbf{13,20\text{ Mbps}}$
    - Elevado: $21,30 \times 1,375 = \mathbf{29,29\text{ Mbps}}$ *(excede o limite de $20\text{ Mbps}$ das Rotas 1, 2 e 6-LEO!)*
  - $D_{\text{up,red}}, D_{\text{up,int}}, D_{\text{up,elev}}$ (com encoder **Kiloview S2 H.265/HEVC** em hardware nas **Opções 1 e 2**):
    - Reduzido: $\mathbf{3,60\text{ Mbps}}$
    - Intermediário: $\mathbf{8,80\text{ Mbps}}$
    - Elevado: $\mathbf{18,20\text{ Mbps}}$ *(cabe com folga nos enlaces de $20\text{ Mbps}$ das Rotas 1, 2 e 6-LEO!)*
  - $D_{\text{down}}$: demanda dimensionada de descida $= 0,50 \times 1,375 = \mathbf{0,6875\text{ Mbps}}$ ($687,5\text{ kbps}$), com reserva estrita na fila prioritária (`DSCP 46 EF`) de $R_{\text{res,down}} = \mathbf{1,50\text{ Mbps}}$.

---

### 3.2. Equação de Capacidade Útil Fim a Fim ($R_{\text{fim-a-fim}}$) e Gargalo Criptográfico
A vazão máxima utilizável de uma rota em cada sentido nunca supera a capacidade do segmento mais restritivo do caminho (incluindo o limite de processamento criptográfico VPN dos roteadores de borda):

$$R_{\text{fim-a-fim}} \le \min\left(C_1, C_2, \dots, C_n, C_{\text{VPN,RSV}}, C_{\text{VPN,OCC}}\right)$$

- **Variáveis atreladas:**
  - $C_i$: capacidade útil disponível no $i$-ésimo meio físico de transmissão ($\text{Mbps}$):
    - Fibra Submarina FPSO: $100,0\text{ Mbps}$ (Down/Up).
    - 4G/LTE Offshore ($20\text{ km}$): $20,0\text{ Mbps}$ Down / $20,0\text{ Mbps}$ Up na Rota 1 ($15,0\text{ Mbps}$ Up na Rota 3/5 na Opção 1; até $18\text{–}20\text{ Mbps}$ na Opção 2 graças à antena marítima Poynting IP68).
    - Satélite LEO no RSV: $100,0\text{ Mbps}$ Down / $20,0\text{ Mbps}$ Up na Opção 1 (`Starlink Standard`) vs. $150,0\text{ Mbps}$ Down / $35,0\text{ Mbps}$ Up na Opção 2 (`Starlink Flat High Performance`).
  - $C_{\text{VPN,RSV}}$: capacidade sustentada de criptografia VPN no gateway do navio RSV ($\mathbf{100,0\text{ Mbps}}$ WireGuard no `Teltonika RUTX11` [Opção 1] vs. $\mathbf{75,0\text{ Mbps}}$ SpeedFusion AES-256 no `Peplink MAX BR1 Mini HW3` [Opção 2]).
  - $C_{\text{VPN,OCC}}$: capacidade sustentada no concentrador do OCC/FPSO ($\mathbf{200,0\text{ Mbps}}$ WG / $470\text{ Mbps}$ IPsec no `MikroTik hEX S` [Opção 1] vs. $\mathbf{850,0\text{ Mbps}}$ WG / $>1.000\text{ Mbps}$ IPsec no `MikroTik RB5009` [Opção 2]).
  - $C_{\text{umb}} = \mathbf{80,0\text{ Mbps}}$: capacidade real full-duplex do par `Blue Robotics Fathom-X` no cabo umbilical até $300\text{ m}$ (avaliada no domínio local).

---

### 3.3. Equações de Atraso Unidirecional ($D_{\text{total}}$), $\text{RTT}_{\text{WAN}}$, Atraso de Vídeo ($D_{\text{vídeo}}$) e Malha Local ($d_{\text{local,R8}}$)
O atraso unidirecional ao longo dos $N$ segmentos entre o OCC e a superfície decompõe-se segundo Kurose:

$$D_{\text{total}} = \sum_{i=1}^{N} \left(d_{\text{proc},i} + d_{\text{fila},i} + d_{\text{trans},i} + d_{\text{prop},i}\right), \quad \text{com } d_{\text{trans},i} = \frac{L}{R_i} \;\;\text{e}\;\; d_{\text{prop},i} = \frac{\text{dist}_i}{v_i}$$

$$\text{RTT}_{\text{WAN}} = D_{\text{ida (\downarrow)}} + D_{\text{volta (\uparrow)}}$$

E para os domínios de aplicação visual e de segurança local na superfície (fora do $\text{RTT}_{\text{WAN}}$):

$$D_{\text{visual,subida}} = D_{\text{volta (\uparrow)}} + d_{\text{umbilical}} + d_{\text{codec}}, \qquad d_{\text{local,R8}} = 2 \times d_{\text{umbilical}} + d_{\text{FSM,Edge}}$$

- **Variáveis atreladas:**
  - $d_{\text{proc,OCC}}$: atraso de processamento + classificação QoS no roteador do OCC ($\mathbf{0,40\text{ ms}}$ no `hEX S` [Opção 1] vs. $\mathbf{0,15\text{ ms}}$ no `RB5009` [Opção 2]).
  - $d_{\text{proc,FPSO}}$: atraso de processamento no roteador do FPSO nas Rotas 1, 3, 4, 5 e 6 ($\mathbf{0,40\text{ ms}}$ na Opção 1 vs. $\mathbf{0,15\text{ ms}}$ na Opção 2).
  - $d_{\text{proc,RSV}}$: atraso de processamento + motor SD-WAN no gateway do RSV ($\mathbf{0,60\text{ ms}}$ no `RUTX11` [Opção 1] vs. $\mathbf{0,30\text{ ms}}$ no `Peplink BR1 Mini` [Opção 2]).
  - $d_{\text{umbilical}} = d_{\text{switch}} + d_{\text{fathom}}$: atraso local unidirecional entre Topside e ROV ($\mathbf{1,55\text{ ms}} = 0,05 + 1,50\text{ ms}$ na Opção 1 [`TL-SG105E` + `Fathom-X`] vs. $\mathbf{1,52\text{ ms}} = 0,02 + 1,50\text{ ms}$ na Opção 2 [`TSW202` + `Fathom-X`]).
  - $d_{\text{codec}} = d_{\text{enc}} + d_{\text{webrtc}}$: atraso total de compressão H.265 e empacotamento WebRTC ($\mathbf{17,0\text{ ms}} = 14,0\text{ ms ASIC Kiloview S2} + 3,0\text{ ms Zero-Copy Pi 4}$ na Opção 1 vs. $\mathbf{15,0\text{ ms}} = 14,0\text{ ms ASIC Kiloview S2} + 1,0\text{ ms Mini PC Core i5}$ na Opção 2).
  - $d_{\text{local,R8}}$: tempo de resposta de ida e volta da malha fechada local na **Rota 8** ($\mathbf{3,55\text{ ms}}$ na Opção 1 vs. $\mathbf{3,24\text{ ms}}$ na Opção 2 — ambos cumprindo com folga o critério $< 5,0\text{ ms}$).

---

### 3.4. Equações de Jitter Médio ($J$), Perda de Pacotes ($P$) e *WAN Smoothing*
Conforme a RFC 3393 (IPDV) e a Seção 3 da Documentação Técnica:

$$J = \frac{\sum_{k=2}^{n} \left|D_k - D_{k-1}\right|}{n - 1}, \qquad P = \left(\frac{N_{\text{env}} - N_{\text{rec}}}{N_{\text{env}}}\right) \times 100\%$$

Na **Opção 2**, quando o modo **SpeedFusion WAN Smoothing** do `Peplink MAX BR1 Mini` está ativo para a fila crítica de comandos (`DSCP 46 EF`), cada datagrama UDP de comando é transmitido redundantemente por 4G e LEO, reduzindo a perda efetiva de comandos à probabilidade conjunta de perda simultânea nos dois enlaces independentes:

$$P_{\text{cmd,Op2}} = P_{\text{4G}} \times P_{\text{LEO}}$$

- **Variáveis atreladas:**
  - $D_k, D_{k-1}$: atrasos de pacotes consecutivos na série temporal ($\text{ms}$); $n$: número total de pacotes amostrados.
  - $N_{\text{env}}, N_{\text{rec}}$: quantidade de pacotes enviados e efetivamente recebidos.
  - $P_{\text{cmd,Op2}} \approx 0,003 \times 0,008 = 0,000024 \approx \mathbf{0,0024\%}$ (perda efetiva de comandos virtualmente nula).

---

### 3.5. Equação do Produto Largura de Banda–Atraso ($\text{BDP}$) e Overhead de MTU VPN
O volume de dados em trânsito simultaneamente no enlace durante um $\text{RTT}$ (essencial para o dimensionamento de janelas TCP e *buffers* de recepção) e o tamanho útil do quadro após encapsulamento VPN são dados por:

$$\text{BDP}_{\text{bytes}} = \frac{R \text{ (bit/s)} \times \text{RTT (s)}}{8} = \frac{R \text{ (Mbps)} \times 10^6 \times \left(\text{RTT}_{\text{ms}} / 1000\right)}{8}, \qquad \text{MTU}_{\text{útil}} = \text{MTU}_{\text{WAN}} - O_{\text{VPN}}$$

- **Variáveis atreladas:**
  - $\text{MTU}_{\text{WAN}} = 1500\text{ bytes}$.
  - $O_{\text{WG}} = 60\text{ bytes}$ ($\text{MTU}_{\text{útil}} = 1420\text{ bytes}$, *overhead* de $\approx 4,2\%$ em pacotes de vídeo no WireGuard).
  - $O_{\text{IPsec}} = 73\text{ a }80\text{ bytes}$ na Opção 1 e $76\text{ a }84\text{ bytes}$ na Opção 2 SpeedFusion ($\text{MTU}_{\text{útil}} = 1400\text{ bytes}$).

---

### 3.6. Equações de Disponibilidade ($A$), Tempo de Failover ($T_{\text{failover}}$), Link Budget 4G ($20\text{ km}$) e Uso de CPU ($U_{\text{CPU}}$)

$$A = \left(\frac{T_{\text{operacional}}}{T_{\text{total}}}\right) \times 100\%, \qquad T_{\text{indisp,30d}} = 720\text{ h} \times \left(1 - \frac{A}{100}\right)$$

$$T_{\text{failover}} = T_{\text{detecção}} + T_{\text{decisão}} + T_{\text{comutação}} + T_{\text{recuperação}}$$

$$\text{FSPL (dB)} = 32,44 + 20\log_{10}(d_{\text{km}}) + 20\log_{10}(f_{\text{MHz}}), \qquad P_{\text{rx,FPSO}} = P_{\text{tx,4G}} + G_{\text{sist,RSV}} + G_{\text{ERB,FPSO}} - \text{FSPL} - L_{\text{mar}}$$

$$U_{\text{CPU,VPN}} = \frac{D_{\text{tráfego}}}{C_{\text{VPN,equipamento}}} \times 100\%$$

- **Variáveis atreladas:**
  - $T_{\text{failover}}$: $\mathbf{1,5\text{ a }2,5\text{ s}}$ na **Opção 1** (detecção por Ping/BFD no `Teltonika RUTX11` + reconvergência WireGuard, acionando preventivamente o *Watchdog* de $1,50\text{ s}$) vs. $\mathbf{0,20\text{ a }0,50\text{ s}}$ na **Opção 2** (*Hot Failover* sub-segundo do `Peplink SpeedFusion`, trocando de rota **antes** do *Watchdog* de $1,50\text{ s}$ disparar!).
  - $t_{\text{watchdog}} = \mathbf{1,50\text{ s}}$: limiar de ausência de *heartbeat* que dispara o estacionamento dinâmico local (*Auto-Depth* / *Auto-Heading* na Rota 8).
  - $P_{\text{tx,4G}} = +23,0\text{ dBm}$ ($200\text{ mW}$); $G_{\text{sist,RSV}} = +4,8\text{ dBi}$ (Opção 1) vs. $+5,2\text{ dBi}$ (Opção 2); $L_{\text{mar}} = 4,2\text{ dB}$ (Opção 1) vs. $1,5\text{ dB}$ (Opção 2 com feixe estabilizado da antena `Poynting OMNI-402-5G`).

---

## 4. Matriz Consolidada de Variáveis Físicas (Opção 1 vs. Opção 2)

| Símbolo | Variável de Dimensionamento | Valor na Opção 1 (Custo Mínimo) | Valor na Opção 2 (Alta Resiliência) | Unidade | Equipamento / Referência Técnica |
| :--- | :--- | :---: | :---: | :---: | :--- |
| $\text{MTU}_{\text{WAN}}$ | MTU Padrão da Interface Ethernet/WAN | $1500$ | $1500$ | $\text{bytes}$ | Quadro Ethernet IEEE 802.3 |
| $O_{\text{WG}}$ | Overhead do Túnel VPN WireGuard (IPv4) | $60$ ($\text{MTU}_{\text{útil}} = 1420$) | $60$ ($\text{MTU}_{\text{útil}} = 1420$) | $\text{bytes/pkt}$ | RouterOS / RutOS ($\approx 4,2\%$ em pacotes grandes) |
| $O_{\text{IPsec}}$ | Overhead do Túnel VPN IPsec / SpeedFusion | $73\text{ a }80$ ($\text{MTU} = 1400$) | $76\text{ a }84$ ($\text{MTU} = 1400$) | $\text{bytes/pkt}$ | IPsec AES (hEX S) vs. SpeedFusion AES-256 (BR1) |
| $d_{\text{proc,OCC}}$ | Atraso de Processamento + QoS no Roteador OCC | $0,40$ | $0,15$ | $\text{ms}$ | `MikroTik hEX S` vs. `MikroTik RB5009UG+S+IN` |
| $d_{\text{proc,FPSO}}$ | Atraso de Processamento no Roteador FPSO | $0,40$ | $0,15$ | $\text{ms}$ | Aplicável nas Rotas 1, 3, 4, 5 e 6 |
| $d_{\text{proc,RSV}}$ | Atraso de Processamento + SD-WAN no Gateway RSV | $0,60$ | $0,30$ | $\text{ms}$ | `Teltonika RUTX11` vs. `Peplink MAX BR1 Mini HW3` |
| $d_{\text{umbilical}}$ | Atraso de Comutação Local + Ponte Fathom-X | $1,55$ ($0,05 + 1,50$) | $1,52$ ($0,02 + 1,50$) | $\text{ms}$ | `TL-SG105E` vs. `TSW202` + `Fathom-X` (Fora da WAN) |
| $d_{\text{codec}}$ | Atraso Total Codificação H.265 + WebRTC | $17,0$ ($14,0 + 3,0$) | $15,0$ ($14,0 + 1,0$) | $\text{ms}$ | `Kiloview S2` ($14\text{ ms}$) + `Pi 4` vs. `Mini PC Core i5` |
| $C_{\text{umb}}$ | Capacidade Máxima Real do Umbilical (Fathom-X) | $80,0$ | $80,0$ | $\text{Mbps}$ | `Blue Robotics Fathom-X` Full-Duplex até $300\text{ m}$ |
| $C_{\text{VPN,RSV}}$ | Capacidade VPN Sustentada no Gateway do RSV | $100,0$ (RUTX11 WG) | $75,0$ (BR1 SpeedFusion) | $\text{Mbps}$ | Limite criptográfico da CPU de borda no navio |
| $C_{\text{VPN,OCC}}$ | Capacidade VPN Sustentada no Concentrador OCC | $200,0$ WG / $470$ IPsec | $850,0$ WG / $>1000$ IPsec | $\text{Mbps}$ | Limite criptográfico em Macaé e no FPSO |
| $D_{\text{up,red}}$ | Demanda de Upload — Cenário Reduzido (H.265) | $3,60$ (H.264: $5,23$) | $3,60$ (H.264: $5,23$) | $\text{Mbps}$ | Já inclui $O = 10\%$ e $M = 25\%$ (fator $1,375$) |
| $D_{\text{up,int}}$ | Demanda de Upload — Cenário Intermediário (H.265) | $8,80$ (H.264: $13,20$) | $8,80$ (H.264: $13,20$) | $\text{Mbps}$ | Já inclui $O = 10\%$ e $M = 25\%$ (fator $1,375$) |
| $D_{\text{up,elev}}$ | Demanda de Upload — Cenário Elevado (H.265) | $18,20$ (H.264: $29,29$) | $18,20$ (H.264: $29,29$) | $\text{Mbps}$ | Viabilizado em links de $20\text{ Mbps}$ pelo `Kiloview S2` |
| $D_{\text{down}}$ | Demanda de Download — Comandos + Sinalização | $0,6875$ (Reserva: $1,50$) | $0,6875$ (Reserva: $1,50$) | $\text{Mbps}$ | Fila prioritária estrita `DSCP 46 (EF)` em UDP |
| $P_{\text{tx,4G}}$ | Potência de Transmissão do Modem 4G no RSV | $+23,0$ ($200\text{ mW}$) | $+23,0$ ($200\text{ mW}$) | $\text{dBm}$ | Potência padrão 3GPP LTE Power Class 3 |
| $G_{\text{sist,RSV}}$ | Ganho Líquido do Sistema de Antena no RSV | $+4,8$ | $+5,2$ (Estabilizado) | $\text{dBi}$ | Antenas Omni $7\text{ dBi}$ vs. `Poynting OMNI-402-5G` IP68 |
| $t_{\text{failover}}$ | Tempo de Detecção e Comutação WAN (Failover) | $1,5\text{ a }2,5$ | $0,20\text{ a }0,50$ | $\text{s}$ | Ping/BFD vs. *SpeedFusion Hot Failover* ($<200\text{ ms}$) |
| $t_{\text{watchdog}}$ | Tempo de Acionamento do Watchdog (Rota 8) | $1,50$ | $1,50$ | $\text{s}$ | Aciona estacionamento dinâmico local $< 5\text{ ms}$ |
| $U_{\text{CPU,elev}}$ | Carga de CPU no Cenário Elevado ($18,20\text{ Mbps}$) | OCC $9\%$ / RSV $18\%$ / Pi4 $10\%$ | OCC $2,1\%$ / RSV $12\%$ / i5 $4,5\%$ | $\%$ | `Kiloview S2` retira $90\%$ da carga da placa de borda |
| $\text{CAPEX}$ | Investimento Total de Hardware (8 Rotas) | $\text{R\$ } 12.882,00$ ($\text{R\$ } 10.682$ $1\times$ LEO) | $\text{R\$ } 32.863,00$ (Op2B: $\text{R\$ } 20.563$) | $\text{R\$}$ | Cotações auditadas no mercado nacional/importação |

---

## 5. Matrizes de Resultados das 8 Rotas (Opção 1 vs. Opção 2)

### 5.1. Matriz das 8 Rotas — OPÇÃO 1 (Custo Mínimo Viável com Encoder Dedicado)
| Rota | Escopo | $D_{\downarrow}$ WAN | $D_{\uparrow}$ WAN | $\text{RTT}_{\text{WAN}}$ | $d_{\text{proc,HW}}$ | Cap. $\downarrow / \uparrow$ | Cenário Elevado s/ H.265 ($29,29$) | Cenário Elevado c/ H.265 ($18,20$) | BDP Int. H.264 / H.265 | Jitter | Perda | Disp. ($T_{\text{down,30d}}$) | $t_{\text{failover}}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Rota 1** | WAN | $30,0\text{ ms}$ | $30,0\text{ ms}$ | **$60,0\text{ ms}$** | $2,80\text{ ms}$ | $20 / 20\text{ Mbps}$ | Não atende | **Atende** | $99 / 66\text{ kB}$ | $8,0\text{ ms}$ | $0,3\%$ | $99,7\%$ ($2,16\text{ h}$) | $2,50\text{ s}$ |
| **Rota 2** | WAN | $55,0\text{ ms}$ | $60,0\text{ ms}$ | **$115,0\text{ ms}$** | $2,00\text{ ms}$ | $100 / 20\text{ Mbps}$ | Não atende | **Atende** | $190 / 126\text{ kB}$ | $18,0\text{ ms}$ | $0,8\%$ | $99,5\%$ ($3,60\text{ h}$) | $2,50\text{ s}$ |
| **Rota 3** | WAN | $70,0\text{ ms}$ | $75,0\text{ ms}$ | **$145,0\text{ ms}$** | $2,80\text{ ms}$ | $80 / 15\text{ Mbps}$ | Não atende | Não atende* | $239 / 160\text{ kB}$ | $22,0\text{ ms}$ | $1,0\%$ | $99,3\%$ ($5,04\text{ h}$) | $2,50\text{ s}$ |
| **Rota 4** | WAN | $40,0\text{ ms}$ | $90,0\text{ ms}$ | **$130,0\text{ ms}$** | $2,80\text{ ms}$ | $30 / 50\text{ Mbps}$ | Atende | **Atende** | $215 / 143\text{ kB}$ | $15,0\text{ ms}$ | $0,7\%$ | $99,4\%$ ($4,32\text{ h}$) | $2,50\text{ s}$ |
| **Rota 5** | WAN | $85,0\text{ ms}$ | $45,0\text{ ms}$ | **$130,0\text{ ms}$** | $2,80\text{ ms}$ | $80 / 15\text{ Mbps}$ | Não atende | Não atende* | $215 / 143\text{ kB}$ | $20,0\text{ ms}$ | $0,8\%$ | $99,2\%$ ($5,76\text{ h}$) | $2,50\text{ s}$ |
| **Rota 6-Fibra** | WAN | $20,0\text{ ms}$ | $20,0\text{ ms}$ | **$40,0\text{ ms}$** | $1,60\text{ ms}$ | $100 / 100\text{ Mbps}$ | Atende | **Atende** | $66 / 44\text{ kB}$ | $5,0\text{ ms}$ | $0,2\%$ | $99,8\%$ ($1,44\text{ h}$) | $1,50\text{ s}$ |
| **Rota 6-LEO** | WAN | $60,0\text{ ms}$ | $65,0\text{ ms}$ | **$125,0\text{ ms}$** | $1,60\text{ ms}$ | $100 / 20\text{ Mbps}$ | Não atende | **Atende** | $206 / 138\text{ kB}$ | $18,0\text{ ms}$ | $0,8\%$ | $99,5\%$ ($3,60\text{ h}$) | $2,50\text{ s}$ |
| **Rota 7** | WAN | $35,0\text{ ms}$ | $40,0\text{ ms}$ | **$75,0\text{ ms}$** | $2,00\text{ ms}$ | $40 / 15\text{ Mbps}$ | Não atende | Não atende* | $124 / 83\text{ kB}$ | $12,0\text{ ms}$ | $0,6\%$ | $99,0\%$ ($7,20\text{ h}$) | $2,50\text{ s}$ |
| **Rota 8** | Local | N/A | N/A | **Local: $3,55\text{ ms}$** | $0,55\text{ ms}$ | $80 / 80\text{ Mbps}$ | N/A | **Sim (Local)** | N/A | $0,2\text{ ms}$ | $0,01\%$ | $99,95\%$ ($0,36\text{ h}$) | Watchdog $1,50\text{ s}$ |

*\*Nota: Nas Rotas 3, 5 e 7 (limitadas a $15\text{ Mbps}$ de upload), ambas as opções atendem integralmente ao Cenário Intermediário ($8,80\text{ Mbps}$ H.265 / $13,20\text{ Mbps}$ H.264) e ajustam dinamicamente o bitrate via WebRTC caso o operador ative o perfil elevado.*

### 5.2. Matriz das 8 Rotas — OPÇÃO 2 (Alta Margem e Resiliência Offshore)
| Rota | Escopo | $D_{\downarrow}$ WAN | $D_{\uparrow}$ WAN | $\text{RTT}_{\text{WAN}}$ | $d_{\text{proc,HW}}$ | Cap. $\downarrow / \uparrow$ | Cenário Elevado s/ H.265 ($29,29$) | Cenário Elevado c/ H.265 ($18,20$) | BDP Int. H.264 / H.265 | Jitter | Perda Enlace (Cmd Efetiva) | Disp. ($T_{\text{down,30d}}$) | $t_{\text{failover}}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Rota 1** | WAN | $27,5\text{ ms}$ | $27,5\text{ ms}$ | **$55,0\text{ ms}$** | $1,20\text{ ms}$ | $20 / 20\text{ Mbps}$ | Não atende | **Atende** | $99 / 60\text{ kB}$ | $5,8\text{ ms}$ | $0,20\%$ ($0,0024\%$) | $99,92\%$ ($0,58\text{ h}$) | **$0,25\text{ s}$** |
| **Rota 2** | WAN | $44,0\text{ ms}$ | $48,0\text{ ms}$ | **$92,0\text{ ms}$** | $0,90\text{ ms}$ | $75 / 35\text{ Mbps}$ | **Atende** | **Atende** | $190 / 101\text{ kB}$ | $13,0\text{ ms}$ | $0,52\%$ ($0,0024\%$) | $99,75\%$ ($1,80\text{ h}$) | **$0,25\text{ s}$** |
| **Rota 3** | WAN | $67,5\text{ ms}$ | $72,5\text{ ms}$ | **$140,0\text{ ms}$** | $1,20\text{ ms}$ | $75 / 18\text{ Mbps}$ | Não atende | **Quase total ($18,0$)** | $239 / 154\text{ kB}$ | $15,8\text{ ms}$ | $0,65\%$ ($0,0024\%$) | $99,55\%$ ($3,24\text{ h}$) | **$0,25\text{ s}$** |
| **Rota 4** | WAN | $37,5\text{ ms}$ | $75,5\text{ ms}$ | **$113,0\text{ ms}$** | $1,20\text{ ms}$ | $30 / 50\text{ Mbps}$ | **Atende** | **Atende** | $215 / 124\text{ kB}$ | $10,8\text{ ms}$ | $0,45\%$ ($0,0024\%$) | $99,65\%$ ($2,52\text{ h}$) | **$0,25\text{ s}$** |
| **Rota 5** | WAN | $71,5\text{ ms}$ | $42,5\text{ ms}$ | **$114,0\text{ ms}$** | $1,20\text{ ms}$ | $75 / 20\text{ Mbps}$ | Não atende | **Atende** | $215 / 125\text{ kB}$ | $14,4\text{ ms}$ | $0,52\%$ ($0,0024\%$) | $99,45\%$ ($3,96\text{ h}$) | **$0,25\text{ s}$** |
| **Rota 6-Fibra** | WAN | $19,0\text{ ms}$ | $19,0\text{ ms}$ | **$38,0\text{ ms}$** | $0,60\text{ ms}$ | $100 / 100\text{ Mbps}$ | **Atende** | **Atende** | $66 / 42\text{ kB}$ | $3,6\text{ ms}$ | $0,13\%$ ($0,13\%$) | $99,92\%$ ($0,58\text{ h}$) | $0,50\text{ s}$ |
| **Rota 6-LEO** | WAN | $60,0\text{ ms}$ | $65,0\text{ ms}$ | **$125,0\text{ ms}$** | $0,60\text{ ms}$ | $100 / 20\text{ Mbps}$ | Não atende | **Atende** | $206 / 138\text{ kB}$ | $13,0\text{ ms}$ | $0,52\%$ ($0,52\%$) | $99,75\%$ ($1,80\text{ h}$) | $0,50\text{ s}$ |
| **Rota 7** | WAN | $35,0\text{ ms}$ | $40,0\text{ ms}$ | **$75,0\text{ ms}$** | $0,90\text{ ms}$ | $40 / 15\text{ Mbps}$ | Não atende | Não atende | $124 / 83\text{ kB}$ | $8,6\text{ ms}$ | $0,39\%$ ($0,0024\%$) | $99,25\%$ ($5,40\text{ h}$) | **$0,25\text{ s}$** |
| **Rota 8** | Local | N/A | N/A | **Local: $3,24\text{ ms}$** | $0,24\text{ ms}$ | $80 / 80\text{ Mbps}$ | N/A | **Sim (Local)** | N/A | $0,2\text{ ms}$ | $0,01\%$ ($0,01\%$) | $99,95\%$ ($0,36\text{ h}$) | Watchdog $1,50\text{ s}$ |

---

## 6. Estrutura de Arquivos, Relatórios e Matrizes Geradas

Ao executar `python3 simulador_rov.py`, o programa gera automaticamente:

- **Relatórios Técnicos em Markdown (`resultados/`):**
  - [`resultados/RELATORIO_OPCAO_1_CUSTO_MINIMO.md`](./resultados/RELATORIO_OPCAO_1_CUSTO_MINIMO.md): Relatório completo da **Opção 1 ($\text{R\$ } 12.882,00$)**.
  - [`resultados/RELATORIO_OPCAO_2_ALTA_RESILIENCIA.md`](./resultados/RELATORIO_OPCAO_2_ALTA_RESILIENCIA.md): Relatório completo da **Opção 2 ($\text{R\$ } 32.863,00$ / 2B: $\text{R\$ } 20.563,00$)**.
  - [`resultados/RELATORIO_VALIDACAO_HIPOTESES.md`](./resultados/RELATORIO_VALIDACAO_HIPOTESES.md): Relatório comparativo consolidado confrontando Opção 1 vs. Opção 2.
- **Matrizes de Dados e Variáveis (`resultados/dados/`):**
  - [`resultados/dados/matriz_variaveis_hardware_op1_op2.csv`](./resultados/dados/matriz_variaveis_hardware_op1_op2.csv): Matriz com todas as variáveis e símbolos de dimensionamento para Opção 1 e Opção 2.
  - [`resultados/dados/matriz_8_rotas_opcao1.csv`](./resultados/dados/matriz_8_rotas_opcao1.csv): Matriz completa das 8 rotas calculada para a Opção 1.
  - [`resultados/dados/matriz_8_rotas_opcao2.csv`](./resultados/dados/matriz_8_rotas_opcao2.csv): Matriz completa das 8 rotas calculada para a Opção 2.
  - [`resultados/dados/matriz_8_rotas_kurose.csv`](./resultados/dados/matriz_8_rotas_kurose.csv): Matriz unificada (Opção 1 + Opção 2).
  - [`resultados/dados/orcamento_bom_op1_op2.csv`](./resultados/dados/orcamento_bom_op1_op2.csv): Lista de materiais (BOM) e cotações auditáveis.
  - [`resultados/dados/simulacao_missao_op1_vs_op2.csv`](./resultados/dados/simulacao_missao_op1_vs_op2.csv): Série temporal de $300\text{ s}$ comparando as duas opções.
  - [`resultados/dados/resumo_validacao.json`](./resultados/dados/resumo_validacao.json): Arquivo JSON estruturado com todos os parâmetros e resultados.
- **Gráficos de Alta Resolução (`resultados/graficos/` e cópias em `figuras/` com os nomes exatos dos placeholders do LaTeX):**
  - [`resultados/graficos/01_comparativo_rtt_8_rotas_op1_op2.png`](./resultados/graficos/01_comparativo_rtt_8_rotas_op1_op2.png) (e [`figuras/grafico_latencia_rotas.png`](./figuras/grafico_latencia_rotas.png))
  - [`resultados/graficos/02_demanda_upload_h264_vs_h265_op1_op2.png`](./resultados/graficos/02_demanda_upload_h264_vs_h265_op1_op2.png) (e [`figuras/grafico_demanda_banda.png`](./figuras/grafico_demanda_banda.png))
  - [`resultados/graficos/03_simulacao_failover_missao_op1_vs_op2.png`](./resultados/graficos/03_simulacao_failover_missao_op1_vs_op2.png) (e [`figuras/grafico_failover.png`](./figuras/grafico_failover.png))
  - [`resultados/graficos/04_bdp_cpu_qos_codec_op1_op2.png`](./resultados/graficos/04_bdp_cpu_qos_codec_op1_op2.png) (e [`figuras/diagrama_qos_video.png`](./figuras/diagrama_qos_video.png))
  - [`resultados/graficos/05_failover_watchdog_e_capex_op1_op2.png`](./resultados/graficos/05_failover_watchdog_e_capex_op1_op2.png) (e [`figuras/fluxograma_failover.png`](./figuras/fluxograma_failover.png))
- **Cockpit Interativo e Firmware Embarcado ESP32 (Rota 8):**
  - [`dashboard_simulador.html`](./dashboard_simulador.html): Simulador visual em tempo real com seletor entre **Opção 1**, **Opção 2** e **Opção 2B**.
  - [`firmware_esp32_failsafe/firmware_esp32_failsafe.ino`](./firmware_esp32_failsafe/firmware_esp32_failsafe.ino): Código em C++ (Arduino IDE) para implementação física da FSM de Fail-Safe (Rota 8) no ESP32.
