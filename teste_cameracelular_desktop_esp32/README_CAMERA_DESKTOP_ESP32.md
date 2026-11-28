# Teste Integrado: Câmera do Celular (Tethering USB) + Desktop Ubuntu + ESP32 (8 LEDs)

Esta pasta implementa a arquitetura direta sem Raspberry Pi:
- **Celular $\leftrightarrow$ Desktop Ubuntu** via **Tethering USB** (auto-detectado pelo servidor Python, ex.: interface `enx...`), transmitindo vídeo ao vivo pelo **IP Webcam** ou pelo **Larix Broadcaster (SRT)**;
- **Desktop Ubuntu $\leftrightarrow$ ESP32 (`/dev/ttyUSB0`)** via **USB Serial (`115200 bps`)**, acionando os **8 LEDs da protoboard** (`W, A, S, D, Q, E, Verde, Vermelho`), medindo o **tempo real de ida e volta (`ms`)** e bloqueando automaticamente o avanço caso o fluxo de vídeo da câmera pare/congele!

---

## 1. Diagrama da Arquitetura

```mermaid
flowchart LR
    subgraph CEL["Celular Android / iOS"]
        APP1["App IP Webcam\nHTTP MJPEG :8080/video"]
        APP2["App Larix Broadcaster\nSRT Push p/ :9000"]
    end

    subgraph PC["Desktop Ubuntu (servidor_camera_esp32.py :8095)"]
        NET["Auto-Detector Tethering USB\n(enx* / usb*)"]
        VID["Receptor MJPEG / FFmpeg SRT\nMede FPS + Mbps + Watchdog Video"]
        HTML["cockpit_camera_esp32.html\nVideo + Cronometro ms + Teclas W/A/S/D/Q/E"]
        SER["Ponte pyserial 115200 bps"]
    end

    subgraph ESP["ESP32 (/dev/ttyUSB0) + Protoboard"]
        LEDS["8 LEDs: W=D22, A=D18, S=D19, D=D21\nQ=D5, E=D4, Verde=D2, Vermelho=D23"]
    end

    APP1 -->|"Cabo USB Tethering"| VID
    APP2 -->|"Cabo USB Tethering (SRT)"| VID
    NET -.-> VID
    VID -->|"Multipart /video_feed"| HTML
    HTML <-->|"POST /api/action & GET /api/state"| SER
    SER <-->|"Cabo USB Serial"| LEDS
```

---

## 2. Como Rodar Agora (Seu Celular e ESP32 Já Estão Conectados!)

### Passo 1 — Gravar o firmware no ESP32
```bash
bash teste_cameracelular_desktop_esp32/01_upload_esp32.sh
```

### Passo 2 — Iniciar o servidor e abrir o Cockpit no navegador
```bash
bash teste_cameracelular_desktop_esp32/02_iniciar_cockpit_camera.sh
```
O Cockpit abrirá em `http://localhost:8095` já com os IPs atuais do seu Tethering USB preenchidos automaticamente!

---

## 3. Como Conectar a Câmera (Escolha seu App Preferido)

### Opção A — Usando o **IP Webcam** (Android — Mais simples)
1. Abra o **IP Webcam** no celular, role até o final da tela e toque em **Iniciar servidor** (*Start server*).
2. No Cockpit (`http://localhost:8095`), mantenha selecionado **📱 IP Webcam** (a URL com o IP USB do seu celular já aparece preenchida automaticamente) e clique em **▶️ Iniciar Vídeo**.

### Opção B — Usando o **Larix Broadcaster** (Android ou iOS — Protocolo **SRT** de baixa latência)
1. No Cockpit (`http://localhost:8095`), selecione **📡 Larix Broadcaster (SRT Listener porta 9000)** e clique primeiro em **▶️ Iniciar Vídeo** (isso abre o receptor `ffmpeg` SRT no seu Ubuntu).
2. Copie a URL `srt://<IP_USB_DO_SEU_UBUNTU>:9000` mostrada na caixa azul do Cockpit.
3. No **Larix Broadcaster** do celular: vá em **Settings (⚙️) → Connections → New connection**, cole essa URL `srt://...:9000`, salve e toque no botão grande de transmitir!

---

## 4. Testes Legais para Fazer na Hora
1. **Comandos + 8 LEDs:** aperte `W`, `A`, `S`, `D`, `Q`, `E` e `Espaço` vendo os LEDs físicos acenderem e o tempo de ida e volta em ms.
2. **Latência Visual (*Glass-to-Glass*):** aponte a câmera do celular para o **Cronômetro de Referência (`00:00.000`)** da tela e tire um *print* — a subtração entre o cronômetro real e o cronômetro dentro do vídeo dá a **Idade Exata da Imagem** em milissegundos!
3. **Proteção Real contra Queda de Câmera:** com o vídeo rodando e `W` aceso, pare a transmissão no app do celular $\rightarrow$ após `650 ms` sem quadros, o servidor avisa o ESP32, que **apaga o LED `W` (trava o avanço às cegas)** e pisca os LEDs **Verde + Vermelho** (`Estado 1`)!
