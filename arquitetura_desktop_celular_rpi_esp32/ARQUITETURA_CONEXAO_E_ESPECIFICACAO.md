# Guia Didático Completo & Estudo para o Pitch — Arquitetura SD-WAN, Servidores Dedicados e Contingência para ROVs

**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**
Pasta da Bancada Física: `arquitetura_desktop_celular_rpi_esp32/`

Este guia foi escrito para você **dominar 100% do funcionamento técnico e conceitual** da sua bancada e apresentar um **Pitch impecável**, cobrindo em detalhes:
1. **Como a sua bancada física espelha a operação real offshore** (Macaé ↔ Bacia de Campos ↔ ROV);
2. **Como funciona o SD-WAN e a separação das rotas** (`Rota 1`, `Rota 2`, `Rota 4 Assimétrica` e `Auto Failover SD-WAN`);
3. **Por que e como separamos Servidores/Portas Dedicadas para Comandos (`:8095`) e para Vídeo (`:8096`)**;
4. **Como funciona o Plano de Contingência em Camadas** (os 5 estados de segurança, a **Rota 8 em `< 5 ms`**, o Watchdog de Vídeo e o filtro Anti-Replay `SEQ`);
5. **Explicação item por item de todos os elementos da interface HTML (`cockpit_occ_desktop.html`)**;
6. **Roteiro prático de demonstração ao vivo para encantar a banca no Pitch.**

---

## 1. De Macaé ao Fundo do Mar: A Analogia Exata da Sua Bancada

No problema real da **BRS Robótica Submarina**, o piloto não fica mais embarcado em alto-mar: ele pilota o ROV sentado no **Centro de Operações em Terra (OCC) em Macaé–RJ**, conectado a uma embarcação de apoio (**Navio RSV / FPSO**) a dezenas ou centenas de quilômetros da costa, que por sua vez desce um **cabo umbilical** até o ROV submerso.

Veja como **cada peça física na sua mesa** cumpre exatamente o papel de uma zona real da arquitetura:

| Equipamento na Bancada | Zona no Projeto Real Offshore | Papel Técnico Exato |
| :--- | :--- | :--- |
| **Desktop Ubuntu** (`192.168.18.130` via cabo **RJ45**) | **Zona 1 — OCC Macaé (Terra)** | Estação de teleoperação onde o piloto vê a câmera ao vivo, monitora a telemetria e envia comandos (`W, A, S, D, Q, E, Espaço`). |
| **Roteador Local** (`192.168.18.1`) | **Backbone / Transporte Costeiro** | Meio de interconexão IP entre o continente (Macaé) e o gateway da embarcação. |
| **Raspberry Pi 3** (`artur@192.168.18.165`) | **Zonas 3 e 4 — Gateway SD-WAN + Computador de Borda no Navio RSV** | Cérebro intermediário no barco: possui **duas interfaces de rede reais** (`wlan0` e `usb0`), separa o servidor de comandos (`:8095`) do servidor de vídeo (`:8096`), mede P50/P95 e **assume o comando sozinho (Rota 8)** se a terra cair! |
| **Celular em Tethering USB** (`usb0` — `10.192.40.85`) | **Câmera Submarina + Enlace WAN 2 (Perfil Satélite LEO)** | Fornece fluxo contínuo de vídeo em tempo real (**IP Webcam** ou **Larix SRT**) por uma segunda interface física dedicada no Raspberry Pi (`usb0`). |
| **ESP32 + 8 LEDs na Protoboard** (`/dev/ttyUSB0` a `115200 bps`) | **ROV Submerso + Cabo Umbilical (`Fathom-X`)** | Controladora embarcada no veículo no fundo do mar: executa comandos em malha de `50 Hz` (`20 ms`), simula sensores/PWMs, descarta pacotes velhos (`SEQ`) e protege o ROV autonomamente se tudo falhar. |

---

## 2. Diagrama Geral da Arquitetura com Duas Rotas e Dois Servidores Dedicados

```mermaid
flowchart LR
    subgraph Z1["ZONA 1: OCC Macaé (Desktop Ubuntu 192.168.18.130)"]
        UI["Navegador Firefox\ncockpit_occ_desktop.html"]
    end

    subgraph MEIO["Transporte de Rede"]
        ROT["Roteador RJ45 <-> Wi-Fi\n(192.168.18.1)"]
    end

    subgraph CEL["Câmera + 2ª Interface Física"]
        APP["Celular Android\nIP Webcam (:8080) / Larix SRT (:9000)"]
    end

    subgraph Z34["ZONAS 3 & 4: Borda no Navio RSV (Raspberry Pi 3 — 192.168.18.165)"]
        IF1["Interface Física 1: wlan0\nROTA 1 (Fibra + 4G Costeiro\nBaixa Latência)"]
        IF2["Interface Física 2: usb0\nROTA 2 (Tethering USB / Satélite LEO\nAlta Vazão de Vídeo)"]
        SRV_CTRL["SERVIDOR DE CONTROLE (:8095)\nHTTP/1.1 Keep-Alive + TCP_NODELAY\nQoS IPTOS_LOWDELAY + SEQ Atômico"]
        SRV_VID["SERVIDOR DE VÍDEO (:8096)\nStream MJPEG Isolado (~22 FPS)\nZero Head-of-Line Blocking"]
        WD["Watchdog OCC & Vídeo\n+ Motor Auto SD-WAN"]
    end

    subgraph ROV["FUNDO DO MAR: ROV Embarcado (ESP32 /dev/ttyUSB0)"]
        FSM["Máquina de 5 Estados + Rota 8 (< 5 ms)\n8 LEDs: W=D22 A=D18 S=D19 D=D21\nQ=D5 E=D4 Verde=D2 Vermelho=D23"]
    end

    UI <-->|"Comandos Prioritários (:8095)"| ROT
    ROT <-->|"Vídeo Isolado (:8096)"| IF1
    IF1 <--> SRV_CTRL
    IF1 <--> SRV_VID
    APP -->|"Cabo USB Tethering"| IF2
    IF2 --> SRV_VID
    SRV_CTRL <--> WD
    SRV_VID <--> WD
    WD <-->|"Umbilical USB Serial 115200 bps"| FSM
```

---

## 3. Pilar 1 do Pitch: O que é o SD-WAN e Como Funcionam as Nossas Rotas

### 3.1. Por que um roteamento comum falha em ROVs offshore?
Em um roteador comum, **todo o tráfego** (tanto os comandos do joystick quanto o vídeo pesado das câmeras) é jogado no mesmo enlace até ele cair por completo. Isso cria dois problemas fatais no mar:
1. **Congestionamento Assimétrico:** um fluxo de vídeo consome de `2 a 18 Mbps` continuamente; já um comando de pilotagem (`W/A/S/D/Q/E`) tem apenas **~80 bytes**, mas precisa cumprir a **meta ideal de `RTT ≤ 100 ms`** definida pela banca (com teto operacional de SLA de **`150 ms`** para a contingência satelital). Se o vídeo entupir a fila do enlace 4G, o comando atrasa e o piloto perde precisão!
2. **Degradação sem Queda Total (*Brownout*):** em alto-mar, o 4G costeiro a `20 km` não "desliga" de vez — antes de cair, a latência sobe para `185+ ms` (`> SLA de 150 ms`) e começa a perder pacotes. Um roteador comum continuaria insistindo no 4G ruim!

### 3.2. A Solução SD-WAN (*Software-Defined WAN*) no Raspberry Pi 3
O **SD-WAN** desacopla a decisão de transporte do meio físico: o Raspberry Pi monitora as **duas interfaces reais simultâneas** (`wlan0` e `usb0`) e aplica **Roteamento Baseado em Políticas por Aplicação (*Application-Aware Policy-Based Routing*)**:

| Modo no Painel | Como Trafega o Comando (`↓`) | Como Trafega o Vídeo (`↑`) | Quando Usar / O que Demonstra no Pitch |
| :--- | :--- | :--- | :--- |
| **⚡ Rota 1 (Fibra + 4G Costeiro)** | `wlan0` (`~28 ms` ida, `RTT ≈ 56 ms ≤ 100 ms`) | `wlan0` (`~30 ms` volta) | Embarcação próxima ao FPSO/costa com sinal 4G limpo. Cumpre com folga a **meta ideal `≤ 100 ms`**, porém divide a banda do 4G com o vídeo. |
| **🛰️ Rota 2 (Satélite LEO — Starlink)** | `usb0`/LEO (`~55 ms` ida, jitter `±10 ms`) | `usb0`/LEO (`~62 ms` volta) | Embarcação afastada sem cobertura 4G. Calibrada para operar dentro do **teto SLA `≤ 150 ms`** (`RTT ≈ 110 ms`, P95 `< 135 ms`). |
| **⭐ Rota 4 Assimétrica (Destaque do Pitch!)** | **`wlan0` Rápida (`~28 ms` ↓, `RTT ≈ 56 ms ≤ 100 ms`)** | **`usb0` / LEO Alta Banda (`~65 ms` ↑)** | **O melhor dos dois mundos:** comandos minúsculos cumprem a **meta `≤ 100 ms`** descendo pelo 4G sem fila, enquanto o vídeo pesado sobe pelo canal USB/satélite sem atrapalhar os comandos! |
| **🔄 Auto SD-WAN (Failover Inteligente)** | Começa na **Rota 4 (`≤ 100 ms`)**; se o 4G degradar (`> 150 ms`), **migra sozinho p/ Rota 2**! | Mantém o vídeo contínuo em `usb0`/LEO | Prova que uma falha no 4G costeiro **não interrompe a missão nem trava o ROV**: o SD-WAN troca de rota em tempo real mantendo **`RTT ≤ 150 ms`**! |

> [!TIP]
> **Frase de impacto para o seu Pitch:**
> *"O comando do piloto pesa menos de 100 bytes, mas não tolera atraso; o vídeo da câmera pesa milhões de bits por segundo, mas o olho humano tolera 100 ms com tranquilidade. Com a nossa **Rota 4 Assimétrica via SD-WAN**, separamos fisicamente a urgência do comando da largura de banda do vídeo!"*

---

## 4. Pilar 2 do Pitch: Por que Criamos Servidores Dedicados para Comando (`:8095`) e Vídeo (`:8096`)

Durante a construção da bancada, vimos na prática o que acontece quando comandos e vídeo dividem a mesma porta HTTP: **as teclas atrasavam e precisavam ser pressionadas várias vezes!** A solução que implementamos é um diferencial técnico fortíssimo para você explicar à banca:

### 4.1. Servidor Dedicado do Plano de Controle — Porta `:8095`
Projetado exclusivamente para **teleoperação determinística e telemetria JSON leve**:
1. **`HTTP/1.1 Keep-Alive` Persistente:** a conexão TCP entre o navegador de Macaé e o Raspberry Pi nunca é fechada entre uma tecla e outra — eliminamos o *3-Way Handshake* TCP no Wi-Fi a cada comando (reduzindo o custo de protocolo para **`0,26 ms` por comando**!).
2. **`TCP_NODELAY` (Algoritmo de Nagle Desativado):** no TCP padrão, o sistema operacional espera de `40 a 200 ms` tentando juntar pacotes pequenos antes de transmitir. Na porta `:8095`, forçamos envio imediato no ar assim que a tecla é tocada.
3. **Marcação QoS `IPTOS_LOWDELAY` (`0x10` / WMM Wi-Fi):** o socket `:8095` marca o cabeçalho IP dos comandos como *Baixo Atraso*, instruindo o rádio Wi-Fi do Raspberry Pi e do roteador a colocar os comandos na **fila prioritária de voz/controle**, passando na frente dos pacotes de vídeo!
4. **Sequenciamento `SEQ` Atômico (`_tx_seq_lock`):** o identificador monotônico `SEQ` é gravado no exato microssegundo em que o comando entra no cabo serial rumo ao ESP32, garantindo que nenhum *heartbeat* de supervisão fure a fila e cause descarte indevido.

### 4.2. Servidor Dedicado do Plano de Vídeo — Porta `:8096`
Projetado exclusivamente para **vazão contínua de imagem (`/video_feed`) sem contaminar o controle**:
1. **Isolamento de Origem no Navegador (*Zero Head-of-Line Blocking*):** navegadores modernos limitam conexões simultâneas por `IP:Porta`. Ao isolar o MJPEG em `192.168.18.165:8096`, um quadro grande de vídeo **jamais bloqueia** um `POST` de comando em `192.168.18.165:8095`!
2. **Política *Latest-Frame-Only* (Descarte de Quadros Velhos):** em teleoperação submarina, **mostrar um vídeo atrasado de 2 segundos atrás é mais perigoso do que pular 1 quadro!** Quando em velocidade real, o buffer do Raspberry Pi entrega sempre `fila_frames[-1]` (o quadro mais novo capturado pela câmera), impedindo acúmulo de atraso (*lag buildup*).
3. **Controle de Cadência (*Pacing* ~22 FPS no Wi-Fi 2.4 GHz):** evita encher o buffer de transmissão do chip Wi-Fi da Raspberry Pi 3 (*bufferbloat*), preservando janela limpa de rádio para os comandos.

---

## 5. Pilar 3 do Pitch: Plano de Contingência em Camadas e a Rota 8 (`< 5 ms`)

Em engenharia submarina, **toda comunicação remota vai falhar em algum momento** (chuva forte no satélite, sombra de antena no FPSO, rompimento de fibra ou até corte do cabo umbilical). Por isso, nossa arquitetura possui **defesa em profundidade distribuída entre o Raspberry Pi 3 e o ESP32**, dividida em **5 Estados de Segurança**:

```mermaid
stateDiagram-v2
    [*] --> E0: Boot + SESSION_INIT
    E0: Estado 0 — OCC Nominal\nLED Verde Fixo | W/A/S/D/Q/E Livres
    E1: Estado 1 — Degradação / Vídeo Congelado\nVerde + Vermelho Piscam | Bloqueia Avanço (W)!
    E2: Estado 2 — FAILSAFE ROTA 8 (Local < 5 ms)\nVermelho Pisca Rápido + LED S Aceso por 4,50 s (Recuo -35%!)
    E3: Estado 3 — ESP32 Autônomo Submarino\nVermelho Fixo | Pairagem Neutra Local (1500 us)
    E4: Estado 4 — Aguardando Confirmação Humana\nVermelho Fixo + Verde Pisca | Travado até Clique Humano

    E0 --> E1: Sem HB >= 0,50 s OU RTT > 150 ms\nOU Câmera Congelou (> 650 ms)
    E1 --> E0: Vídeo/Link normalizou (< 1,50 s)
    E0 --> E2: Queda Comando/Cabo RJ45 >= 1,50 s
    E1 --> E2: Queda Comando/Cabo RJ45 >= 1,50 s
    E2 --> E3: Perda total >= 15,0 s OU Corte Umbilical
    E2 --> E4: Link estável por 3,00 s contínuos
    E3 --> E4: Umbilical + Link estáveis por 3,00 s
    E4 --> E0: Operador clica "CONFIRMAR RETOMADA"
```

### Detalhamento Didático de Cada Camada de Proteção:
1. **Proteção contra "Pilotagem às Cegas" (*Watchdog* Independente de Vídeo — `650 ms`):**
   - E se os comandos (`wlan0`) continuarem funcionando perfeitamente, mas a **câmera do celular (`usb0`) travar ou desligar**?
   - O piloto apertaria `W` (frente) olhando para uma foto congelada e bateriam o ROV numa tubulação!
   - Nosso Raspberry Pi mede em tempo real a idade do último quadro JPEG: se passar de **`650 ms` sem quadro novo**, ele avisa imediatamente o ESP32 (`VID=1850`), que entra no **`Estado 1`**: **apaga o LED `W` (bloqueia avanço!)** e pisca Verde + Vermelho!
2. **Rota 8 — Contingência Local Autônoma na Embarcação (`1,50 s` / Malha `< 5 ms`):**
   - Se o link com Macaé cair por **`≥ 1,50 s`** (seja clicando em *Cortar Comando WAN* ou **puxando fisicamente o cabo RJ45 do Desktop!**), o veículo não pode ficar derivando na correnteza perto da jaqueta da plataforma:
     1. O **LED Verde (`D2`) apaga** na hora (autoridade remota de Macaé **revogada**);
     2. O **LED Vermelho (`D23`) pisca rápido** indicando emergência Rota 8;
     3. **O LED `S` (`D19` — Ré) acende sozinho por exatos `4,50 s`** aplicando `-35%` de propulsão reversa (`PWM 1360 µs`) para afastar o ROV da estrutura submarina em segurança, e depois estaciona em *hovering* mantendo profundidade!
3. **Contingência Extrema no Fundo do Mar (`Estado 3` — Corte de Umbilical / `15,0 s`):**
   - E se o próprio computador do navio travar ou o cabo umbilical romper? O microcontrolador **ESP32** dentro do ROV possui seu próprio *watchdog* independente de `50 Hz`: zera imediatamente os propulsores (`1500 µs` neutro), acende o **LED Vermelho fixo** e mantém controle local de profundidade.
4. **Retomada Segura (*Human-in-the-Loop* — `Estado 4`):**
   - Quando a conexão volta, o sistema **não devolve os motores abruptamente ao joystick** (evitando trancos perigosos): ele exige **`3,00 s` ininterruptos de link limpo**, entra no `Estado 4` (LED Vermelho fixo + LED Verde piscando) e **só libera o ROV quando o piloto clica conscientemente em `🔓 CONFIRMAR RETOMADA DE AUTORIDADE`**.
5. **Filtro Anti-Replay Monotônico (`SEQ`):**
   - Todo pacote carrega um contador `SEQ` estritamente crescente (`1, 2, 3...`). Se um pacote velho atrasado na rede satelital chegar fora de ordem (`SEQ ≤ ultimoSeqAceito`), o ESP32 **descarta na hora (`SEQ_DROP`)** em `< 200 µs` e incrementa o contador de segurança na tela!

---

## 6. Guia Completo de Todos os Elementos do HTML (`cockpit_occ_desktop.html`)

Abaixo está o significado exato de cada bloco da interface que você vê em `http://192.168.18.165:8095`:

### Topo (Cabeçalho de Status Global — 5 *Badges* Dinâmicos)
1. **`RPi3 (192.168.18.165): CPU XX% · YY.Y°C`:** confirma que o navegador em Macaé está conectado em `Keep-Alive` ao Raspberry Pi 3 e exibe em tempo real a carga do processador ARM e a temperatura térmica do SoC (lidos de `/proc/stat` e `/sys/class/thermal`).
2. **`ATIVA: ROTA_4_ASSIMETRICA` (ou `SD-WAN FAILOVER ➔ ROTA 2`):** mostra qual rota está efetivamente transportando o tráfego naquele instante. Fica amarelo automaticamente quando o *Auto SD-WAN* executa *failover*!
3. **`CÂMERA ONLINE (XX.X FPS)`:** indica se o servidor de vídeo no Raspberry Pi está recebendo quadros vivos do celular (`< 650 ms`).
4. **`ESP32 ONLINE (/dev/ttyUSB0)`:** confirma que a porta USB serial está aberta **e** recebendo telemetria JSON válida a `10 Hz` do ESP32.
5. **`ESTADO 0: OCC_MACAE_NOMINAL`:** mostra o estado atual da Máquina de Proteção de 5 Estados embarcada no ESP32 (muda de verde para amarelo, vermelho ou roxo conforme o estado).

---

### Coluna da Esquerda — SD-WAN, Duas Interfaces Físicas e Câmera
- **Bloco `1. Duas Interfaces Reais & Rotas SD-WAN (RPi 3)`:**
  - **Cartão `⚡ ROTA 1 (wlan0)`:** mostra o IP Wi-Fi real do Raspberry Pi (`192.168.18.165`) e a taxa real de bytes por segundo (`↓ RX KB/s · ↑ TX KB/s`) lida do kernel Linux (`/proc/net/dev`).
  - **Cartão `🛰️ ROTA 2 (usb0)`:** mostra o IP USB do celular em Tethering (`ex.: 10.192.40.85`) e quantos `KB/s` de vídeo estão entrando pelo cabo USB em tempo real! *(Prova visual para a banca de que o vídeo entra por `usb0` e sai por `wlan0`!).*
  - **4 Botões Seletores de Rota (`Rota 1`, `Rota 2`, `Rota 4 Assimétrica`, `Auto SD-WAN`):** trocam instantaneamente a política de roteamento no gateway.
  - **Checkbox `🌊 Emular atraso offshore`:**
    - **Desmarcado (Padrão):** opera na **Velocidade Física Máxima da Bancada (`0 ms` artificial)** para resposta instantânea de teclado.
    - **Marcado:** injeta os atrasos e *jitters* das rotas marítimas (`~56 ms ≤ 100 ms` na Rota 1/4 vs `~110 ms ≤ 150 ms` na Rota 2) tanto nos comandos quanto no buffer de vídeo para medir diferenças reais de P50/P95!
  - **Botão `📡 Simular Queda/Latência Alta no 4G Costeiro`:** degrada o enlace 4G para `~185 ms` (`> SLA de 150 ms`). Se você estiver fixo na Rota 1, o ROV entra em `Estado 1 (Degradação)`; se você estiver em **`Auto SD-WAN`**, o sistema migra sozinho para a **Rota 2 (Satélite LEO, `~110 ms`)** e o ROV continua operando normalmente!
- **Bloco `2. Câmera do Celular no Raspberry Pi 3`:**
  - Permite escolher **IP Webcam (HTTP MJPEG)** ou **Larix Broadcaster (SRT na porta 9000)**, preenche automaticamente o IP USB detectado do celular, inicia/para o vídeo e ativa o **Watchdog de Vídeo (`> 650 ms`)**.

---

### Coluna Central — Vídeo Submarino, Cronômetro Óptico, KPIs e Pilotagem + 8 LEDs
- **Palco de Vídeo (`Visão Submarina Ao Vivo`):** exibe o stream vindo da porta dedicada `:8096` do Raspberry Pi 3.
- **`CRONÔMETRO DE REFERÊNCIA (00:00.000)`:** relógio de alta precisão a `60 Hz` (`requestAnimationFrame`). Quando você aponta a câmera do celular para esse relógio e tira um *print* da tela, a subtração `Relógio Real − Relógio dentro do Vídeo` mede fisicamente a **latência *Glass-to-Glass* (Idade da Imagem em ms)**!
- **6 Cartões de KPIs (Indicadores Quantitativos de Engenharia):**
  1. **`Ida e Volta Cmd (OCC↔ESP32)`:** tempo total medido no navegador desde o aperto da tecla até o retorno do `CMD_ACK` do ESP32, detalhando quanto foi **Rota WAN**, quanto foi **Cabo USB Serial (`~3–5 ms`)** e quantos **microssegundos (`µs`)** o processador do ESP32 levou!
  2. **`Mediana (P50) / P95` (+ link `zerar`):** estatística profissional sobre os últimos 120 comandos:
     - **P50 (Mediana):** tempo típico que 50% dos comandos levam;
     - **P95 (Percentil 95):** pior caso estatístico (95% dos comandos chegam abaixo desse valor — métrica exigida em SLAs industriais!).
  3. **`Canais da Rota Efetiva`:** resume por onde desce o comando (`↓`) e por onde sobe o vídeo (`↑`).
  4. **`Vídeo (Taxa / Bitrate)`:** quadros por segundo (`FPS`), largura de banda (`Mbps`) e idade em `ms` do último quadro recebido pelo Raspberry Pi.
  5. **`Saúde Raspberry Pi 3`:** uso percentual de CPU, temperatura do chip e IP do cliente OCC conectado.
  6. **`Última Tecla / Anti-Replay`:** último comando aceito, número `SEQ` atual e quantos pacotes velhos/repetidos o ESP32 já bloqueou (`Descartes`).
- **Bloco `4. Pilotagem` + `Espelho dos 8 LEDs no ESP32`:**
  - Teclado virtual clicável (também acionado pelas teclas `W, A, S, D, Q, E, Setas, Espaço`) ao lado do espelho em tempo real dos **8 LEDs físicos da protoboard** (`W=D22, A=D18, S=D19, D=D21, Q=D5, E=D4, Verde=D2, Vermelho=D23`) e botão **`🔄 Resetar ESP32`**.
  - **Barra `Output ESP32`:** mostra a ação mecânica equivalente dos propulsores (ex.: `AVANCANDO PARA FRENTE (+45%)` ou `FAILSAFE ROTA 8: RECUO SEGURO (-35%)`).

---

### Coluna da Direita — Injeção de Falhas, Rota 8, Sensores e Auditoria
- **Bloco `5. Falhas Independentes & Rota 8 (< 5 ms)`:**
  - `✅ Operação Nominal`: restaura todos os enlaces à normalidade;
  - `⚠️ Cortar Comando WAN`: simula queda total de Macaé — conte `1,50 s` e veja nos LEDs físicos o Verde apagar, o Vermelho piscar e o **LED `S` acender sozinho por `4,50 s`**!
  - `❄️ Simular Vídeo Congelado`: simula travamento de câmera mantendo telemetria viva — tente apertar `W` e mostre para a banca que o sistema **recusa avançar às cegas**!
  - `✂️ Simular Corte de Umbilical`: leva imediatamente ao `Estado 3` (ESP32 autônomo no fundo do mar);
  - **Caixa amarela `Teste Físico Real da Rota 8`:** permite puxar de verdade o cabo RJ45 do Desktop para provar que a Rota 8 funciona fisicamente sem clique nenhum!
  - `🔓 CONFIRMAR RETOMADA DE AUTORIDADE`: só habilita quando o ROV está no `Estado 4` após `3,00 s` de link estável;
  - `🛡️ Testar Anti-Replay`: envia propositalmente um comando com `SEQ` antigo (`SEQ_atual - 5`) para mostrar o contador **`Descartes`** subindo instantaneamente sem mover os LEDs!
- **Bloco `6. Sensores Submarinos & PWMs (ESP32)`:** exibe profundidade (`m`) + *setpoint*, bússola/rumo (`°`), *pitch* (`°`), temperatura da água (`°C`), corrente/tensão da bateria e pulsos PWM (`1100–1900 µs`, neutro em `1500 µs`) calculados a `50 Hz` dentro do ESP32.
- **Bloco `7. Log SD-WAN (RPi 3) & JSON ESP32`:** caixa-preta cronológica mostrando cada troca de rota, *failover*, *watchdog* e os pacotes JSON puros vindos da serial do ESP32.

---

## 7. Roteiro Campeão de 3 Minutos para Apresentar no Pitch

1. **Abertura (30 s — Mostre os 2 fluxos reais):**
   - Aponte para o painel: mostre no cartão **`ROTA 2 (usb0)`** os `~250 KB/s` de vídeo entrando pelo cabo USB do celular no Raspberry Pi e saindo pelo **`ROTA 1 (wlan0)`** para o Desktop via RJ45, enquanto você aperta `W, A, S, D, Q, E` acendendo os LEDs em `< 15 ms` graças aos **servidores dedicados (`:8095` controle Keep-Alive vs `:8096` vídeo)**.
2. **Demonstração SD-WAN Assimétrico & Auto Failover (60 s):**
   - Marque **`🌊 Emular atraso offshore`**, clique em **`zerar`** nas estatísticas, aperte `W/A/D` algumas vezes na **Rota 4 Assimétrica** (~`56–65 ms` P50, **cumprindo a meta ideal `≤ 100 ms`!**) e depois na **Rota 2 LEO** (~`110–120 ms` P50, **dentro do teto SLA `≤ 150 ms`!**) — mostre como a Rota 4 protege a latência do comando!
   - Agora selecione **`🔄 Auto SD-WAN`** e clique em **`📡 Simular Queda no 4G Costeiro`**: mostre o badge mudando sozinho para **`SD-WAN FAILOVER ➔ ROTA 2`** sem travar o ROV!
3. **Demonstração do Plano de Contingência & Rota 8 (60 s):**
   - Com o LED **`W`** aceso (ROV avançando em direção a uma estrutura), clique em **`⚠️ Cortar Comando WAN`** (ou puxe o cabo RJ45 do Desktop!):
   - Em **`1,50 s`**, aponte para a protoboard: **o LED `W` e o Verde apagam, o Vermelho dispara e o LED `S` (Ré) acende sozinho por `4,50 s`** afastando o ROV do perigo em malha local de `< 5 ms`!
   - Clique em **`✅ Operação Nominal`** (ou reconecte o cabo): mostre que após `3,00 s` o ROV entra no **`Estado 4`** e **continua travado por segurança** até você clicar em **`🔓 CONFIRMAR RETOMADA DE AUTORIDADE`**!
4. **Fechamento (30 s — Vídeo Congelado + Anti-Replay):**
   - Clique em **`🛡️ Testar Anti-Replay`** (mostre o pacote atrasado sendo descartado na hora) e feche o aplicativo de câmera no celular para mostrar o **Watchdog real de vídeo (`> 650 ms`)** bloqueando o avanço às cegas automaticamente!

---

## 8. Comandos Rápidos de Operação

```bash
# 1. Atualizar automaticamente os arquivos no Raspberry Pi 3, iniciar os servidores (:8095 e :8096) e abrir o Firefox:
bash arquitetura_desktop_celular_rpi_esp32/03_iniciar_remoto_e_abrir_cockpit.sh

# (Opcional) Apenas enviar arquivos sem reiniciar:
bash arquitetura_desktop_celular_rpi_esp32/02_enviar_para_raspberry.sh

# (Opcional) Regravar um ESP32 plugado diretamente na USB do Desktop:
bash arquitetura_desktop_celular_rpi_esp32/01_gravar_esp32_no_desktop.sh
```
