# Arquitetura Simplificada (1 Aparelho = 1 Função): Laptop Windows + 3 Celulares + Raspberry Pi 3 + ESP32

**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**
Pasta do Projeto: `arquitetura_windows_3celulares_rpi_esp32/`

> [!NOTE]
> Nesta versão com **3 celulares**, nenhum celular precisa fazer duas coisas ao mesmo tempo. Cada equipamento tem **1 única responsabilidade física**, deixando a montagem, o raciocínio das rotas e a apresentação no Pitch 100% claros!
> *(Por enquanto foi criada apenas esta pasta e este documento `.md` de especificação com os diagramas).*

---

## 1. Regra de Ouro: 1 Equipamento = 1 Função Única

Para acabar com qualquer confusão mental de quem está roteando o quê, dividimos os **6 equipamentos físicos** assim:

| Equipamento | Sua Única Função na Bancada | O que Representa no Projeto Real (Offshore) |
| :--- | :--- | :--- |
| **Laptop Windows** | **Tela e Teclado do Piloto (`OCC`)** | **OCC em Macaé–RJ:** abre o Cockpit HTML, recebe o vídeo, envia `W/A/S/D/Q/E` e mede RTT (`P50/P95`). |
| **Celular 1** | **SÓ Link 1 (Rede Rápida)** | **Fibra + 4G Costeiro (`Rota 1`):** faz apenas papel de roteador/ponte Wi-Fi rápida (`≤ 100 ms`). *Não roda câmera!* |
| **Celular 2** | **SÓ Link 2 (Rede Reserva / Vídeo)** | **Satélite LEO Starlink (`Rota 2`):** faz apenas o papel do 2º enlace WAN independente (`≤ 150 ms`). *Não roda câmera!* |
| **Celular 3** | **SÓ CÂMERA do ROV** | **Câmera Submarina:** abre apenas o app **IP Webcam** ou **Larix Broadcaster** filmando ao vivo. *Não serve internet para ninguém!* |
| **Raspberry Pi 3** | **Cérebro do Navio (`Topside RSV`)** | **Gateway SD-WAN + Borda:** junta o vídeo do Celular 3, recebe ordens do Laptop Windows pelos Links 1/2, isola `:8095`/`:8096` e aciona a **Rota 8** se a terra cair. |
| **ESP32 + 8 LEDs** | **O ROV no Fundo do Mar** | **Controladora Submarina + Umbilical:** recebe os comandos em `50 Hz`, simula sensores/PWMs, bloqueia pacotes velhos (`SEQ`) e acende os 8 LEDs. |

---

## 2. Diagrama Visual: Quem Liga em Quem

Veja como fica extremamente fácil visualizar os fios e conexões quando o **Celular 3 é só a Câmera** (ligada no lado do ROV / Raspberry Pi 3):

```mermaid
flowchart LR
    subgraph TERRA["TERRA: OCC Macaé (Laptop Windows)"]
        LAP["Laptop Windows\nNavegador Cockpit HTML\n+ Scripts PowerShell (.ps1)"]
    end

    subgraph REDES["DOIS ENLACES DE REDE INDEPENDENTES (SEM CÂMERA!)"]
        C1["📱 CELULAR 1 — SÓ LINK 1\n(Representa Fibra + 4G Costeiro)\nMeta Ideal: RTT <= 100 ms"]
        C2["📱 CELULAR 2 — SÓ LINK 2\n(Representa Satélite LEO)\nTeto SLA: RTT <= 150 ms"]
    end

    subgraph NAVIO["NAVIO RSV: Raspberry Pi 3 (Gateway SD-WAN & Borda)"]
        RPI["🍓 Raspberry Pi 3\n• Porta :8095 Controle (Keep-Alive + TCP_NODELAY)\n• Porta :8096 Vídeo Isolado (~22 FPS)\n• Watchdog Vídeo (> 650 ms) & OCC (1,50 s)"]
    end

    subgraph FUNDO["FUNDO DO MAR: Sensores & Atuadores"]
        C3["📷 CELULAR 3 — SÓ CÂMERA\nApp IP Webcam (:8080) ou Larix SRT (:9000)\n(Plugado por Cabo USB no RPi 3 -> usb0)"]
        ESP["🔌 ESP32 + 8 LEDs\nW=D22 A=D18 S=D19 D=D21\nQ=D5 E=D4 Verde=D2 Vermelho=D23\n(Cabo USB Serial 115200 bps)"]
    end

    LAP <-->|"Via Interface 1\n(Comandos Rápidos ↓)"| C1
    C1 <-->|"Rota 1\n(wlan0 no RPi 3)"| RPI

    LAP <-->|"Via Interface 2\n(Contingência / Vídeo ↑)"| C2
    C2 <-->|"Rota 2\n(2º Caminho IP no RPi 3)"| RPI

    C3 -->|"Cabo USB direto no RPi 3\n(Só envia vídeo!)"| RPI
    RPI <-->|"Umbilical USB\n(Rota 8 local < 5 ms)"| ESP
```

> [!TIP]
> **Por que deixar o Celular 3 (Câmera) plugado no Raspberry Pi 3 deixa tudo óbvio?**
> 1. **Espelha 100% a vida real:** no mar, a câmera fica **no ROV/navio** (junto do Raspberry Pi e do ESP32), **não** no escritório em terra!
> 2. **Você não precisa pensar em "qual celular faz vídeo e internet ao mesmo tempo":** o Celular 3 **só filma** e entrega o vídeo no cabo USB (`usb0`) do Raspberry Pi 3.
> 3. **Proteção local real:** o Raspberry Pi 3 mede cada quadro do Celular 3 antes mesmo de mandar para a internet — se você fechar a câmera no Celular 3 (`> 650 ms`), o RPi 3 manda o ESP32 travar o avanço (`W`) imediatamente!

---

## 3. Detalhe Prático: Como Ligar Fisicamente os 3 Celulares

Na hora de montar em cima da mesa, siga esta lista direta:

### 3.1. O lado do ROV / Navio (Raspberry Pi 3)
- **Porta USB 1 do RPi 3:** Cabo USB do **ESP32** (`/dev/ttyUSB0`).
- **Porta USB 2 do RPi 3:** Cabo USB do **Celular 3 (Só Câmera)** com **Tethering USB** ligado e app **IP Webcam** (ou **Larix**) aberto. *(Ele NÃO precisa ter chip nem internet — o cabo USB serve apenas para levar a imagem direto para dentro do Raspberry Pi 3!).*
- **Wi-Fi do RPi 3 (`wlan0`):** Conectado no Hotspot Wi-Fi criado pelo **Celular 1** (**Link 1**).

### 3.2. Como o Celular 2 (Só Link 2) fecha o 2º caminho real entre Laptop Windows e Raspberry Pi 3?
Como o Raspberry Pi 3 já vem de fábrica com **1 Wi-Fi integrado (`wlan0`)** (ligado ao Celular 1) e **1 porta Ethernet (`eth0`) + portas USB livres**, existem **2 formas** de ligar o **Celular 2** para fechar a **Rota 2 real**:

1. **Forma A — Sem nenhum adaptador extra (Dados Móveis + VPN/Túnel ou USB Tethering alternado):**
   - **Laptop Windows** conecta no **Hotspot Wi-Fi do Celular 1** (ou USB Tethering do Celular 1) **E** no **USB Tethering do Celular 2** (com 4G ligado).
   - No **Raspberry Pi 3**, o `wlan0` conecta no **Celular 1**. Se você também plugar um link para o Celular 2 (ou usar dados móveis/túnel WireGuard leve sobre a 2ª rede caso o RPi tenha acesso IP a ela), os dois caminhos operam simultaneamente.
   - *(Caso não haja 2ª interface física de rede conectada no Raspberry Pi 3 no dia da feira, os perfis **Rota 1**, **Rota 2**, **Rota 4 Assimétrica** e **Auto SD-WAN** continuam funcionando via emulação calibrada no RPi 3, usando os 2 links ligados no Windows).*
2. **Forma B — Com 2 redes físicas reais simultâneas no RPi 3 (Ideal se tiver 1 adaptador USB-WiFi extra ou roteador no cabo `eth0`):**
   - **`wlan0` do RPi 3** conectado no **Celular 1 (Hotspot 1)** $\leftrightarrow$ **Laptop Windows (Wi-Fi)**;
   - **`eth0` ou `wlan1` (adaptador USB-WiFi) no RPi 3** conectado na rede do **Celular 2** $\leftrightarrow$ **Laptop Windows (USB Tethering no Celular 2)**.
   - Assim existem **2 cabos/caminhos físicos de ponta a ponta**: se você desligar o **Celular 1**, os pacotes migram fisicamente pela rede do **Celular 2**!

---

## 4. Como Ficam as Rotas SD-WAN, Servidores Dedicados e o Critério de 100 / 150 ms

Com os papéis limpos (`Celular 1 = Link 1`, `Celular 2 = Link 2`, `Celular 3 = Só Câmera`), o funcionamento das rotas fica transparente:

| Modo no Cockpit (Laptop Windows) | Caminho dos Comandos (`↓`) | Caminho do Vídeo do Celular 3 (`↑`) | Latência Alvo (Banca) |
| :--- | :--- | :--- | :--- |
| **⚡ Rota 1 (Fibra + 4G Costeiro)** | Pelo **Celular 1** (`wlan0` do RPi 3) | Pelo **Celular 1** (`wlan0` do RPi 3) | **`~56 ms` (`≤ 100 ms` Meta Ideal)** |
| **🛰️ Rota 2 (Contingência LEO)** | Pelo **Celular 2** (perfil LEO) | Pelo **Celular 2** (perfil LEO) | **`~110 ms` (`≤ 150 ms` Teto SLA)** |
| **⭐ Rota 4 Assimétrica (Pitch)** | **Celular 1** (rápido, sem vídeo entupindo!) | **Celular 2** (ou canal de vídeo isolado `:8096`) | **Cmd `~56 ms ≤ 100 ms` \| Vídeo `+65 ms`** |
| **🔄 Auto SD-WAN** | Começa no **Celular 1 (Rota 4)**; se o Link 1 degradar (`> 150 ms`), **migra sozinho para a Rota 2!** | Mantém vídeo contínuo | **Sempre `≤ 150 ms` sem intervenção humana** |
| **🚨 Rota 8 (Contingência Local)** | **Não depende de nenhum dos links!** RPi 3 ↔ ESP32 local via USB | — | **Aciona em `1,50 s` \| Malha local `< 5 ms`** |

### Separação dos Servidores no Raspberry Pi 3 (Baixo Delay)
Mesmo com o Laptop sendo **Windows**, o servidor no Raspberry Pi 3 mantém os dois planos fisicamente isolados:
- **Porta `:8095` — Servidor de Controle:** `HTTP/1.1 Keep-Alive` (mantém a conexão TCP aberta com o navegador do Windows), `TCP_NODELAY`, marcação Wi-Fi **`IPTOS_LOWDELAY`** e **`SEQ` atômico** — zero teclas perdidas ou atrasadas.
- **Porta `:8096` — Servidor de Vídeo:** stream isolado vindo exclusivamente do **Celular 3**, descartando quadros velhos (*Latest-Frame-Only*) a `~22 FPS` para não entupir o Wi-Fi.

---

## 5. Sequência de Comunicação e Máquina de Contingência (5 Estados)

```mermaid
sequenceDiagram
    autonumber
    actor Piloto as Piloto (Laptop Windows)
    participant Nav as Navegador Windows (Cockpit)
    participant L1 as Celular 1 (Só Link 1)
    participant L2 as Celular 2 (Só Link 2)
    participant RPi as Raspberry Pi 3
    participant C3 as Celular 3 (Só Câmera USB)
    participant ESP as ESP32 + 8 LEDs

    C3->>RPi: Vídeo contínuo via USB (Só imagem, zero rede WAN)
    RPi-->>L2: Sobe vídeo isolado (:8096) p/ tela do Windows (Rota 4)
    L2-->>Nav: Exibe câmera + cronômetro 00:00.000

    Piloto->>Nav: Aperta tecla W (Avançar)
    Nav->>L1: POST Keep-Alive (:8095) pelo Link 1 rápido
    L1->>RPi: Entrega comando no wlan0
    RPi->>ESP: CMD:SEQ=N,BTN=CIMA... (USB Serial)
    Note over ESP: Acende LED W (D22) + Verde (D2)
    ESP-->>RPi: CMD_ACK JSON
    RPi-->>Nav: Calcula RTT (Meta <= 100 ms), P50 e P95

    Note over RPi,ESP: SE LINK 1 + LINK 2 CAÍREM (>= 1,50 s) -> ROTA 8 LOCAL
    RPi->>ESP: Corta Heartbeat -> LED Vermelho pisca + LED S (D19) acende 4,50 s!
```

```mermaid
stateDiagram-v2
    [*] --> E0: Boot + SESSION_INIT
    E0: Estado 0 — OCC Nominal\nLED Verde Fixo | W/A/S/D/Q/E Livres
    E1: Estado 1 — Degradação / Vídeo Congelado\nVerde + Vermelho Piscam | Bloqueia Avanço (W)!
    E2: Estado 2 — FAILSAFE ROTA 8 (< 5 ms local)\nVermelho Pisca Rápido + LED S Aceso por 4,50 s (Recuo -35%)
    E3: Estado 3 — ESP32 Autônomo Submarino\nVermelho Fixo | Pairagem Neutra Local (1500 us)
    E4: Estado 4 — Aguardando Confirmação Humana\nVermelho Fixo + Verde Pisca | Travado até Clique Humano

    E0 --> E1: Sem HB >= 0,50 s OU RTT > 150 ms\nOU Celular 3 (Câmera) Congelou (> 650 ms)
    E1 --> E0: Vídeo/Link normalizou (< 1,50 s)
    E0 --> E2: Queda Total Laptop <-> RPi 3 >= 1,50 s
    E1 --> E2: Queda Total Laptop <-> RPi 3 >= 1,50 s
    E2 --> E3: Perda Serial >= 15,0 s OU Corte Umbilical
    E2 --> E4: Link estável por 3,00 s contínuos
    E3 --> E4: Umbilical + Link estáveis por 3,00 s
    E4 --> E0: Operador clica "CONFIRMAR RETOMADA"
```

---

## 6. Próximos Passos (Quando Você For Implementar no Laptop Windows)

Quando formos criar os códigos nesta pasta `arquitetura_windows_3celulares_rpi_esp32/`, o trabalho será mínimo porque cada aparelho tem um papel isolado:
1. Criar scripts **PowerShell (`.ps1`)** no Laptop Windows (`01_testar_rede_windows.ps1`, `02_enviar_para_raspberry.ps1`, `03_iniciar_remoto_e_abrir_cockpit.ps1`) usando `ssh`/`scp` nativos do Windows.
2. Apontar o servidor do **Raspberry Pi 3** para receber o vídeo exclusivo do **Celular 3** (USB) e gerenciar o **Link 1 (Celular 1)** e **Link 2 (Celular 2)** com **Meta ≤ 100 ms** / **SLA 150 ms**.
3. Manter intacto o firmware **`esp32_rov_final.ino`** dos 8 LEDs no ESP32.
