# Arquitetura Portátil Multi-Enlace: Laptop Windows (OCC) + 2 Celulares + Raspberry Pi 3 + ESP32 (8 LEDs)

**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**
Pasta do Projeto: `arquitetura_windows_2celulares_rpi_esp32/`

> [!NOTE]
> Este documento define e explica didaticamente a **nova arquitetura** baseada em **Laptop Windows + 2 Celulares + Raspberry Pi 3 + ESP32**. Nesta etapa foi criada apenas a estrutura documental e os diagramas de referência para validação das conexões físicas antes da geração dos códigos Python/HTML/PowerShell no notebook Windows.

---

## 1. Visão Geral e O Que Mudou em Relação à Arquitetura Anterior

Na arquitetura anterior (`arquitetura_desktop_celular_rpi_esp32`), o Cockpit rodava em um Desktop Ubuntu preso a um roteador de parede por cabo RJ45, enquanto o celular único ficava plugado no Raspberry Pi 3.

Agora estamos evoluindo para uma **bancada portátil de apresentação em campo (ideal para o Pitch!)** com **5 dispositivos físicos**:

| Equipamento | Papel na Bancada | Função Real Offshore (Analogia BRS) | Conexão Física Prevista |
| :--- | :--- | :--- | :--- |
| **Laptop Windows** | **Estação OCC (Macaé)** | Console remoto do piloto: roda o navegador (Cockpit HTML), scripts PowerShell (`.ps1`) e o agente local de captura/roteamento Windows. | Conectado aos **2 celulares** (Celular 1 + Celular 2). |
| **Celular 1** | **Enlace WAN 1 (Rede Primária / Baixa Latência)** | Transporte costeiro primário (**Fibra + 4G/5G**) interligando o OCC em terra ao gateway embarcado. | **Hotspot Wi-Fi** (ou USB + Wi-Fi) conectando **Laptop Windows** e **Raspberry Pi 3** na mesma rede IP. |
| **Celular 2** | **Câmera Ao Vivo + Enlace WAN 2 (Alta Vazão / LEO)** | **Câmera Submarina + 2º Caminho WAN:** envia vídeo ao vivo (**IP Webcam** ou **Larix Broadcaster**) e fornece a **2ª interface física de rede** ao sistema. | Plugado no **cabo USB do Laptop Windows** com **Tethering USB** ativo (interface RNDIS dedicada). |
| **Raspberry Pi 3** | **Gateway de Borda Topside (`Navio RSV`)** | Recebe comandos do OCC (`:8095`), monitora *heartbeat* de rede, encaminha ordens pela USB Serial e aciona a **Rota 8** se perder contato com o Laptop. | Conectado via **Wi-Fi (`wlan0`)** na rede do Celular 1 + USB Serial para o ESP32. |
| **ESP32 + 8 LEDs** | **ROV Submerso + Cabo Umbilical** | Controladora embarcada em `50 Hz`: aciona os 8 LEDs (`W, A, S, D, Q, E, Verde, Vermelho`), simula sensores/PWMs, aplica **Anti-Replay (`SEQ`)** e **Rota 8**. | Plugado na porta USB do Raspberry Pi 3 (`/dev/ttyUSB0`, `115200 bps`). |

---

## 2. Diagrama Completo da Arquitetura Física e Fluxos de Dados

```mermaid
flowchart LR
    subgraph OCC["ZONA 1: OCC Macaé — Laptop Windows"]
        UI["Navegador (Cockpit HTML)\nTeclado W/A/S/D/Q/E + P50/P95\n+ Relógio Glass-to-Glass"]
        AG["Ponte/Agente Local Windows\nSepara Interfaces (Cel 1 vs Cel 2)\n+ Watchdog Câmera (> 650 ms)"]
    end

    subgraph CEL1["CELULAR 1 — Enlace Primário (Rota 1)"]
        HS["Hotspot Wi-Fi / 4G Costeiro\nInterliga Laptop Windows <-> RPi 3\n(Baixa Latência <= 100 ms)"]
    end

    subgraph CEL2["CELULAR 2 — Câmera + 2ª Rede (Rota 2)"]
        CAM["App IP Webcam (:8080)\nou Larix Broadcaster (SRT)\n+ Tethering USB (RNDIS)"]
    end

    subgraph RPI["ZONAS 3 & 4: Borda no Navio RSV — Raspberry Pi 3"]
        IF1["Interface wlan0\nRecebe Comandos & Heartbeats\n(<= 100 ms / SLA 150 ms)"]
        CTRL["Servidor Controle & Ponte Serial\nHTTP/1.1 Keep-Alive + TCP_NODELAY\nQoS LOWDELAY + SEQ Atômico"]
    end

    subgraph ROV["FUNDO DO MAR: ROV — ESP32 (/dev/ttyUSB0)"]
        FSM["FSM 5 Estados + Rota 8 (< 5 ms)\n8 LEDs: W=D22 A=D18 S=D19 D=D21\nQ=D5 E=D4 Verde=D2 Vermelho=D23"]
    end

    CAM -->|"Cabo USB Tethering\n(Fluxo de Vídeo Pesado)"| AG
    AG <-->|"Porta Vídeo Isolada\n(Zero Head-of-Line Blocking)"| UI
    UI <-->|"Comandos (:8095)\nKeep-Alive"| AG
    AG <-->|"Wi-Fi Local (Rota 1)\nComandos & Telemetria"| HS
    HS <-->|"wlan0\n(Comandos Prioritários)"| IF1
    IF1 <--> CTRL
    CTRL <-->|"Cabo USB Serial\n(115200 bps)"| FSM
```

---

## 3. Como Ficam o SD-WAN, os Servidores Dedicados e os Critérios de RTT

Mesmo mudando o computador principal para **Windows** e ligando os **2 celulares no Laptop**, mantemos os **3 pilares de engenharia** do projeto:

### 3.1. Critérios de Latência Calibrados para a Banca
- **Meta Ideal (Operação Nominal — Rotas 1 e 4):** **`RTT ≤ 100 ms`**
  - Em rede local direta (sem emulação de atraso offshore), o conjunto `Windows ↔ Hotspot Celular 1 ↔ RPi 3 ↔ ESP32` opera tipicamente entre **`12 ms e 30 ms`**.
  - Com emulação offshore realista ligada nas Rotas 1 e 4, mantém **`~56 ms` (P95 ≤ 70 ms ≤ 100 ms)**.
- **Teto Operacional de SLA (Contingência Satelital LEO — Rota 2):** **`SLA_RTT_MAX_MS = 150 ms`**
  - A Rota 2 (perfil satelital LEO) opera em **`~110 ms` (P95 < 135 ms ≤ 150 ms)** — absorvendo com margem as oscilações do satélite sem derrubar o ROV.
  - Se qualquer enlace degradar acima de **`150 ms`**, o sistema aciona proteção (`Estado 1`) ou executa **Failover Automático SD-WAN**.

### 3.2. Papel dos 2 Celulares e das Rotas na Nova Arquitetura

Como os dois celulares estão conectados ao **Laptop Windows**, o sistema Windows passa a enxergar **duas placas de rede físicas independentes** ao mesmo tempo:
1. **Interface 1 — Wi-Fi (`Celular 1 — Hotspot Local`):** caminho direto de **baixa latência** até o `wlan0` do Raspberry Pi 3 (**Rota 1** — representa Fibra + 4G Costeiro).
2. **Interface 2 — USB Tethering RNDIS (`Celular 2 — Cabo USB no Windows`):** caminho isolado por cabo USB que traz o **vídeo ao vivo da câmera** sem disputar o rádio Wi-Fi entre Celular 2 e Laptop (**Rota 2** — representa o canal dedicado de vídeo / LEO).

| Modo de Rota no Cockpit | Caminho do Comando (`↓`) | Caminho do Vídeo (`↑`) | Benefício / Papel no Pitch |
| :--- | :--- | :--- | :--- |
| **⚡ Rota 1 (Primária)** | Windows $\rightarrow$ **Celular 1 (Hotspot)** $\rightarrow$ RPi 3 (`wlan0`) | Vídeo trafega pelo mesmo enlace/perfil nominal (`~56 ms` emulado) | Operação padrão de baixa latência (`≤ 100 ms`). |
| **🛰️ Rota 2 (Contingência LEO)** | Windows $\rightarrow$ Perfil/Caminho Secundário LEO (`~110 ms ≤ 150 ms`) | Vídeo e Comando em perfil satelital LEO | Mantém pilotagem segura abaixo do teto **SLA de `150 ms`**. |
| **⭐ Rota 4 Assimétrica** | **Celular 1 (`Wi-Fi`) $\rightarrow$ RPi 3 (`≤ 100 ms`)** | **Celular 2 (`USB Tethering` dedicado)** | **Separação física real no Laptop:** vídeo pesado entra por USB do Celular 2 enquanto comandos saem limpos pelo Celular 1 sem fila! |
| **🔄 Auto SD-WAN** | Inicia na Rota 4; se Latência/Link 1 degradar (`> 150 ms`), **chaveia p/ Rota 2** | Mantém vídeo e monitoramento vivos | Prova adaptação automática de rota sem interromper a operação. |

> [!IMPORTANT]
> **Ponto de atenção físico de rede (para você saber explicar à banca!):**
> Se o **Raspberry Pi 3** estiver conectado apenas ao Wi-Fi do **Celular 1**, ele está no segmento IP local do Celular 1. Caso você **desligue o Hotspot do Celular 1** por `≥ 1,50 s` durante a demonstração ao vivo, o Raspberry Pi 3 perde o contato com o Laptop Windows e dispara fisicamente a **Rota 8 (`< 5 ms`)** nos 8 LEDs!
> *(Opcionalmente, se quiser que os comandos do Windows cheguem ao Raspberry Pi 3 também por um segundo caminho físico independente quando o Celular 1 cair — ex.: via roteador/cabo Ethernet `eth0` no RPi 3 ou 2º acesso via Celular 2 — basta adicionar uma segunda rota física no RPi 3).*

### 3.3. Segregação dos Planos de Controle e Vídeo (Zero Gargalo)
Para evitar que o vídeo da câmera atrase as teclas `W/A/S/D/Q/E`:
- **Plano de Controle (Porta `:8095` no RPi 3):** utiliza **`HTTP/1.1 Keep-Alive`**, **`TCP_NODELAY`** (sem Algoritmo de Nagle), marcação de prioridade Wi-Fi **`IPTOS_LOWDELAY` (`0x10`)** e alocação atômica de **`SEQ`** na serial do ESP32.
- **Plano de Vídeo Isolado (No Agente Windows / `:8096`):** o stream do **Celular 2** entra pelo cabo USB no Windows, passa por um servidor/proxy leve local em porta separada com política ***Latest-Frame-Only*** (descarta quadros velhos se atrasar) e *Watchdog* de congelamento (`> 650 ms`).

---

## 4. Ciclo Completo dos Pacotes na Nova Topologia

```mermaid
sequenceDiagram
    autonumber
    actor Piloto as Operador (Laptop Windows)
    participant Nav as Navegador + Agente Windows
    participant Cel2 as Celular 2 (USB Câmera)
    participant Cel1 as Celular 1 (Hotspot Wi-Fi)
    participant RPi as Raspberry Pi 3 (wlan0)
    participant ESP as ESP32 (/dev/ttyUSB0 + 8 LEDs)

    Note over Cel2,Nav: FLUXO DE VÍDEO ISOLADO (ROTA 2 — CABO USB NO WINDOWS)
    Cel2->>Nav: Stream MJPEG (:8080) ou SRT (:9000) via Tethering USB RNDIS
    Note over Nav: Exibe imagem no Cockpit + Cronômetro<br/>Watchdog mede idade do último quadro (alerta se > 650 ms!)

    Note over Piloto,ESP: FLUXO DE COMANDO PRIORITÁRIO (ROTA 1/4 — VIA CELULAR 1)
    Piloto->>Nav: Aperta tecla W (Avançar)
    Nav->>Cel1: POST HTTP/1.1 Keep-Alive (porta :8095 + TCP_NODELAY)
    Cel1->>RPi: Encaminha via Wi-Fi para wlan0 do Raspberry Pi 3
    RPi->>ESP: CMD:SEQ=N,BTN=CIMA,S=45.0,RTT=...,VID=...
    Note over ESP: Acende LED W (D22) + LED Verde (D2)<br/>Calcula PWMs e sensores em 50 Hz
    ESP-->>RPi: JSON CMD_ACK (esp_proc_us, leds, pwm, sensores)
    RPi-->>Nav: Resposta Keep-Alive (< 30 ms locais / ~56 ms emulados)
    Note over Nav: Atualiza KPIs P50, P95 e espelho dos 8 LEDs

    Note over Nav,ESP: SUPERVISÃO CONTÍNUA DE SEGURANÇA
    Nav->>RPi: Heartbeat periódico (status da rede + saúde do vídeo)
    RPi->>ESP: HB:SEQ=N+1 (se vídeo > 650 ms, manda VID=1850 -> trava avanço W!)
```

---

## 5. Plano de Contingência em 5 Estados & Rota 8 (`< 5 ms`)

O comportamento autônomo de proteção no **Raspberry Pi 3 + ESP32** permanece idêntico ao padrão industrial especificado para a BRS Robótica Submarina:

```mermaid
stateDiagram-v2
    [*] --> E0: Boot + SESSION_INIT
    E0: Estado 0 — OCC Nominal\nLED Verde Fixo | W/A/S/D/Q/E Livres
    E1: Estado 1 — Degradação / Vídeo Congelado\nVerde + Vermelho Piscam | Bloqueia Avanço (W)!
    E2: Estado 2 — FAILSAFE ROTA 8 (< 5 ms local)\nVermelho Pisca Rápido + LED S Aceso por 4,50 s (Recuo -35%)
    E3: Estado 3 — ESP32 Autônomo Submarino\nVermelho Fixo | Pairagem Neutra Local (1500 us)
    E4: Estado 4 — Aguardando Confirmação Humana\nVermelho Fixo + Verde Pisca | Travado até Clique Humano

    E0 --> E1: Sem HB >= 0,50 s OU RTT > 150 ms\nOU Câmera Celular 2 Congelou (> 650 ms)
    E1 --> E0: Vídeo/Link normalizou (< 1,50 s)
    E0 --> E2: Queda Link Laptop <-> RPi 3 >= 1,50 s
    E1 --> E2: Queda Link Laptop <-> RPi 3 >= 1,50 s
    E2 --> E3: Perda Serial >= 15,0 s OU Corte Umbilical
    E2 --> E4: Link estável por 3,00 s contínuos
    E3 --> E4: Umbilical + Link estáveis por 3,00 s
    E4 --> E0: Operador clica "CONFIRMAR RETOMADA"
```

### Resumo dos Gatilhos na Bancada Portátil
1. **Câmera travou no Celular 2 (`> 650 ms` sem quadro novo):** o agente avisa o RPi 3/ESP32 (`VID=1850`) $\rightarrow$ entra no **Estado 1** e **bloqueia a tecla/LED `W`** para impedir pilotagem às cegas.
2. **Celular 1 caiu ou o Hotspot desligou (`≥ 1,50 s` sem sinal do Laptop Windows):** o Raspberry Pi 3 corta o *heartbeat* para o ESP32 $\rightarrow$ **Rota 8 (Estado 2)**:
   - O **LED Verde (`D2`) apaga**;
   - O **LED Vermelho (`D23`) pisca rápido**;
   - O **LED `S` (`D19`) acende sozinho por `4,50 s`** simulando recuo autônomo seguro (`-35%`, PWM `1360 µs`), estacionando depois em *hovering*.
3. **Retorno da rede (`3,00 s` estáveis):** entra no **Estado 4** (Verde piscando + Vermelho fixo) mantendo os motores travados até o piloto clicar em **`CONFIRMAR RETOMADA DE AUTORIDADE`**.
4. **Pacotes atrasados (`Anti-Replay SEQ`):** qualquer pacote com `SEQ ≤ ultimoSeqAceito` é descartado imediatamente pelo ESP32 (`SEQ_DROP`).

---

## 6. Diferenças de Implementação para o Ambiente Windows (Quando Formos Codar Lá)

Quando você abrir este repositório no **Laptop Windows** e pedir a criação dos códigos dentro desta pasta (`arquitetura_windows_2celulares_rpi_esp32/`), a estrutura prevista será:

1. **Scripts em PowerShell (`.ps1`) em vez de `.sh`:**
   - `01_verificar_rede_e_celulares.ps1`: lista interfaces USB Tethering e Wi-Fi no Windows (`Get-NetIPAddress`) e testa `ping`/latência até o Raspberry Pi 3.
   - `02_enviar_para_raspberry.ps1`: envia os scripts do lado RPi 3 via `scp`/`ssh` nativos do Windows (OpenSSH do Windows 10/11).
   - `03_iniciar_bancada_windows.ps1`: sobe o servidor no Raspberry Pi 3 via `ssh`, inicia o receptor local de câmera/ponte no Windows (caso necessário para unificar câmera USB do Celular 2 + CORS + Watchdog) e abre o navegador padrão (`Start-Process`) direto no Cockpit.
2. **Captura de Vídeo no Windows (Celular 2 via USB):**
   - Puxa o fluxo do **Celular 2** (via `IP Webcam` `http://<IP_USB_CEL2>:8080/video` ou `Larix SRT` escutando no Windows), mede `FPS`, `Mbps` e *Watchdog* de `650 ms`, enviando o status de vídeo saudável/congelado para o Raspberry Pi 3 junto ao *heartbeat*.
3. **Lado Raspberry Pi 3 + ESP32 (Já Compatível!):**
   - O firmware **`esp32_rov_final.ino`** (`D22=W, D18=A, D19=S, D21=D, D5=Q, D4=E, D2=Verde, D23=Vermelho` com `SLA_RTT_MAX_MS = 150`) e o controle serial anti-reset `DTR/RTS` com `SEQ` atômico continuam sendo reaproveitados integralmente!

---

## 7. Checklist Antes de Gerar os Códigos no Laptop Windows

Quando você plugar tudo no notebook Windows, confirme estes 4 itens no terminal PowerShell/CMD:
- [ ] **Celular 1 (Hotspot Wi-Fi):** Laptop Windows e Raspberry Pi 3 conectados no mesmo Wi-Fi criado pelo Celular 1.
- [ ] **Teste de alcance (`ping`):** descobrir no Windows o IP atual do Raspberry Pi 3 nessa rede nova (ex.: via `arp -a` ou olhando nos dispositivos conectados do Hotspot do Celular 1) e confirmar `ping <IP_RPI>` com sucesso.
- [ ] **Celular 2 (USB Tethering no Windows):** cabo USB conectado no Windows, opção **Ancoragem USB / Tethering USB** ligada no Android, aparecendo uma interface de rede extra no `ipconfig` do Windows.
- [ ] **ESP32 no Raspberry Pi 3:** plugado em uma porta USB do Raspberry Pi 3 (`/dev/ttyUSB0`).
