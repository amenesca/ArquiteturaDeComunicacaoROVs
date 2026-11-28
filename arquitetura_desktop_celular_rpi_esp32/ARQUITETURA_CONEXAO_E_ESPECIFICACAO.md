# Nova Arquitetura: Desktop (Sem Wi-Fi) + Celular (USB Tethering + Câmera) + Roteador + Raspberry Pi + ESP32 (8 LEDs)

> **Status:** Documento de especificação e diagrama físico/lógico (etapa de aprovação antes da geração dos códigos).

---

## 1. Papel de Cada Equipamento Disponível

| Equipamento | Papel na Arquitetura | Interfaces Físicas Utilizadas |
| :--- | :--- | :--- |
| **Desktop Ubuntu (sem Wi-Fi)** | **OCC Macaé (Estação do Operador):** abre a interface HTML no navegador, captura teclas (`W, A, S, D, Q, E, Espaço`), exibe o vídeo ao vivo da câmera do celular e o cronômetro de milissegundos para medir latência visual (*glass-to-glass*) e de ida/volta. | Apenas **USB** (conectada ao Celular com Tethering USB ativo). |
| **Celular** | **Dupla função na bancada:**<br>1. **Ponte de Rede / Roteamento:** conecta o Desktop via USB Tethering à rede Wi-Fi do Roteador.<br>2. **Câmera do ROV ao vivo:** transmite vídeo em tempo real pela câmera do próprio aparelho. | **USB** (Tethering para o Desktop) + **Wi-Fi** (conectado ao Roteador). |
| **Roteador** | **Switch / Ponto de Acesso Local:** interliga a rede Wi-Fi do Celular com o cabo Ethernet da Raspberry Pi na mesma sub-rede LAN (ex.: `192.168.0.0/24` ou `192.168.1.0/24`). | **Wi-Fi** (Celular) + **Cabo Ethernet RJ45** (Raspberry Pi). |
| **Raspberry Pi** | **Gateway Topside / Borda:** recebe comandos HTTP do Desktop, encaminha via USB Serial (`115200 bps`) para o ESP32, devolve telemetria/tempos de resposta e, opcionalmente, atua como proxy/medidor de vídeo e atraso de rede (`tc netem`). | **Cabo Ethernet RJ45** (Roteador) + **USB** (ESP32). |
| **ESP32 (c/ 8 LEDs na Protoboard)** | **ROV Embarcado:** valida sequência (`SEQ`), executa Failsafe (Watchdog `1,50 s`), simula sensores fictícios e aciona os 8 LEDs físicos (`W, A, S, D, Q, E, Verde, Vermelho`). | **Cabo USB Serial (`115200 bps`)** ligado à Raspberry Pi. |

---

## 2. Diagrama de Conexões Físicas e Fluxo de Dados

```mermaid
flowchart LR
    subgraph DESK["Desktop Ubuntu (Sem Wi-Fi)"]
        UI["Interface HTML no Navegador\nTeclas W/A/S/D/Q/E + Video Ao Vivo + Cronometro ms"]
        USB_PC["Interface Tethering USB\nEx.: 192.168.42.x"]
    end

    subgraph CEL["Celular (Ponte USB + Camera)"]
        CAM["Camera do Celular\nApp MJPEG HTTP / Stream"]
        NAT["Roteamento Interno Android\nTethering USB <-> Wi-Fi"]
    end

    subgraph ROT["Roteador Local (LAN + Wi-Fi)"]
        AP["Rede Wi-Fi + Switch RJ45\nSub-rede Ex.: 192.168.0.0/24"]
    end

    subgraph RPI["Raspberry Pi (Ethernet + USB)"]
        GW["Gateway Python HTTP + Proxy Video\nPorta 8080"]
        SER["Ponte Serial pyserial\n115200 bps"]
    end

    subgraph ESP["ESP32 + Protoboard 8 LEDs"]
        FW["Firmware ROV + Watchdog 1,50s"]
        LEDS["W=D22 | A=D18 | S=D19 | D=D21\nQ=D5 | E=D4 | Verde=D2 | Verm=D23"]
    end

    UI <-->|"HTTP / MJPEG sobre USB"| USB_PC
    USB_PC <-->|"Cabo USB (Tethering)"| NAT
    CAM -->|"Modo A: Direto p/ Desktop\nou Modo B: Wi-Fi p/ RPi"| NAT
    NAT <-->|"Wi-Fi do Roteador"| AP
    AP <-->|"Cabo Ethernet RJ45"| GW
    GW <--> SER
    SER <-->|"Cabo USB Serial"| FW
    FW --> LEDS
```

---

## 3. Fluxo Temporal: Comandos vs. Vídeo da Câmera (Ida e Volta)

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operador (Desktop)
    participant HTML as Interface HTML (Desktop)
    participant Cel as Celular (Tethering + Camera)
    participant RPi as Raspberry Pi (via Roteador)
    participant ESP as ESP32 (8 LEDs)

    Note over Op,ESP: FLUXO DE COMANDO (DOWNLINK) E RETORNO (IDA E VOLTA)
    Op->>HTML: Aperta tecla W (Cima)
    HTML->>Cel: POST http://IP_RPI:8080/api/action (via USB Tethering)
    Cel->>RPi: Encaminha via Wi-Fi Roteador -> Cabo Ethernet
    RPi->>ESP: USB Serial CMD:SEQ=N,BTN=W,S=45...
    Note over ESP: Acende LED W (D22) + LED Verde (D2)<br/>Calcula sensores ficticios e esp_proc_us
    ESP-->>RPi: JSON CMD_ACK (seq_echo=N, leds={W:1...})
    RPi-->>Cel: HTTP 200 OK JSON (rtt_usb_ms + sensores + leds)
    Cel-->>HTML: Entrega via Tethering USB -> Desktop mede Ida e Volta Total (ms)

    Note over Cel,HTML: FLUXO DE VIDEO DA CAMERA DO CELULAR (UPLINK)
    alt Modo B - Video passando pela Raspberry Pi (Recomendado p/ Etapa 2)
        Cel->>RPi: Stream MJPEG via Wi-Fi Roteador (http://IP_WIFI_CEL:8080/video)
        RPi-->>HTML: Relay /video_feed (RPi mede FPS/atraso ou aplica tc netem)
    else Modo A - Video direto Celular -> Desktop via USB
        Cel-->>HTML: Stream MJPEG direto pelo IP do Tethering USB (latencia minima)
    end
```

---

## 4. Especificações Críticas de Rede (Para Funcionar Sem Conflito)

Como o Desktop está conectado **exclusivamente pelo Tethering USB do celular** e a comunicação até a Raspberry Pi passa pelo **Wi-Fi do Roteador**, existem **4 regras obrigatórias de rede** que garantem que tudo funcione de primeira:

1. **Topologia de Sub-redes e NAT do Celular:**
   - **Enlace USB (`Desktop <-> Celular`):** o Tethering USB cria uma sub-rede privada entre o PC e o celular (tipicamente `192.168.42.0/24` ou `192.168.x.0/24`, onde o gateway padrão no Desktop passa a ser o IP USB do celular).
   - **Enlace Roteador (`Celular <-> Roteador <-> Raspberry Pi`):** o Celular (via Wi-Fi) e a Raspberry Pi (via cabo Ethernet) ficam na **mesma sub-rede da LAN do Roteador** (ex.: `192.168.0.0/24` ou `192.168.1.0/24`).
   - **Por que todas as conexões devem partir do Desktop (ou da RPi para o Celular)?** No Tethering USB padrão (Android/iOS), o celular faz **NAT unidirecional**:
     - O **Desktop consegue abrir conexões HTTP para o IP da Raspberry Pi** (`http://IP_RPI:8080`) e para o **IP USB do Celular** (`http://IP_USB_CEL:8080`), recebendo as respostas de volta normalmente.
     - A Raspberry Pi **não** consegue iniciar uma conexão TCP diretamente para o IP USB do Desktop (`192.168.42.x`), pois o NAT do celular bloqueia conexões entrantes pela interface Wi-Fi destinadas à sub-rede USB.
     - Portanto, o **Desktop sempre inicia as requisições** (`GET /api/state`, `POST /api/action`, `GET /video_feed`), e **a interface HTML roda localmente no Desktop** (ou servida pela RPi em `http://IP_RPI:8080` acessada pelo Desktop).

2. **Atenção ao Roteador sem Internet vs. Dados Móveis (4G/5G) do Celular:**
   - Se o Roteador ligado à Raspberry Pi **não tiver acesso à internet** e os Dados Móveis do celular estiverem ligados, o sistema do celular pode tentar enviar o tráfego do Tethering USB pela rede 4G/5G em vez do Wi-Fi do Roteador, impedindo o Desktop de enxergar o IP local da Raspberry Pi!
   - **Regra operacional durante o teste:** deixe os **Dados Móveis desligados** no celular (ou confirme *"Manter conexão Wi-Fi sem internet"* quando o aviso aparecer), garantindo que o Wi-Fi do Roteador seja a rota ativa para `192.168.0.x` / `192.168.1.x`.

3. **Como Enviar a Câmera do Celular para a Interface HTML (Sem Bloqueio de HTTPS):**
   - Navegadores móveis (Chrome/Safari no celular) **bloqueiam** o acesso à câmera via JavaScript (`getUserMedia`) quando a página é aberta em `http://` comum (exigem `https://` com certificado válido).
   - **Solução prática e estável (zero erro de certificado):** usar um aplicativo leve de câmera IP no celular (por exemplo, **IP Webcam** no Android) transmitindo **MJPEG em HTTP** na porta `8080` (ou `8081`).
   - Assim, tanto o **Desktop** quanto a **Raspberry Pi** leem o vídeo simplesmente abrindo `http://IP_CELULAR:PORTA/video` e a interface HTML exibe o stream dentro de uma tag `<img src="...">` sem precisar de certificados SSL.
   - *(Opcionalmente, se preferir abrir uma página web no próprio celular usando a câmera sem instalar app, será necessário servir a página da câmera em **HTTPS** com certificado autoassinado gerado pela Raspberry Pi/Desktop e aceitar o aviso de segurança no celular.)*

4. **Dois Modos de Vídeo Selecionáveis na Nova Interface:**
   - **Modo A — Câmera Direta (Celular $\rightarrow$ Desktop pelo Cabo USB):** o Desktop lê `http://IP_USB_CELULAR:PORTA/video`. Útil para ver a imagem com latência mínima de referência.
   - **Modo B — Câmera via Raspberry Pi (`Celular -> Roteador -> RPi -> Roteador -> Celular -> Desktop`):** a Raspberry Pi recebe o stream do celular pela LAN (`http://IP_WIFI_CELULAR:PORTA/video`), repassa em `/video_feed` na porta `8080`, permite sobrepor carimbo de tempo/telemetria ou aplicar atraso `tc netem`, e entrega para o Desktop — possibilitando demonstrar o conceito completo de **Idade da Imagem ($\uparrow$)** vs. **Idade do Comando ($\downarrow$)** filmando o cronômetro da tela!

---

## 5. Mapeamento dos 8 LEDs na Protoboard (ESP32 ligado à Raspberry Pi)

> Mantém exatamente o mapeamento já validado no desktop (com `E` em `D4` e `LED Verde` em `D2` para manter a USB Serial `UART0` em `RX0/TX0` livre):

| Pino ESP32 | Função / Tecla | Comportamento |
| :--- | :--- | :--- |
| **`D22`** | LED **`W`** (Avançar / Cima) | Acende quando comando `W` está ativo no Estado 0 |
| **`D18`** | LED **`A`** (Esquerda / Yaw -) | Acende quando comando `A` está ativo no Estado 0 |
| **`D19`** | LED **`S`** (Recuar / Baixo) | Acende com tecla `S` **e também automaticamente por `4,50 s` no Failsafe Rota 8** |
| **`D21`** | LED **`D`** (Direita / Yaw +) | Acende quando comando `D` está ativo no Estado 0 |
| **`D5`** | LED **`Q`** (Subir / Heave -) | Acende quando comando `Q` está ativo no Estado 0 |
| **`D4`** | LED **`E`** (Descer / Heave +) | Acende quando comando `E` está ativo no Estado 0 |
| **`D2`** | **Indicador LED Verde** | Fixo no Estado 0 \| Pisca lento no Estado 1 e Estado 4 \| Apagado nos Estados 2 e 3 |
| **`D23`** | **Indicador LED Vermelho** | Apagado no Estado 0 \| Pisca lento no Estado 1 \| Pisca rápido no Estado 2 \| Fixo nos Estados 3 e 4 |

---

## 6. Estrutura Planejada dos Códigos (Para a Próxima Etapa Após Aprovação)

Quando você confirmar esta especificação, serão criados nesta mesma pasta (`arquitetura_desktop_celular_rpi_esp32/`):

1. `rpi_gateway_camera.py`: servidor que rodará na **Raspberry Pi** (porta `8080`) com:
   - Ponte Serial USB (`115200 bps`) conectada ao ESP32 + 8 LEDs;
   - *Relay* MJPEG opcional da câmera do celular (`/video_feed`) para o Modo B + carimbo de *timestamp*;
   - API `/api/state` e `/api/action` compatível com a rede atravessando `Desktop <-> Tethering USB <-> Celular <-> Roteador <-> RPi`.
2. `cockpit_desktop.html`: interface HTML no **Desktop** integrando:
   - Controle `W/A/S/D/Q/E/Espaço`, espelho dos 8 LEDs, sensores fictícios e medição de Ida/Volta;
   - Painel ao vivo da **Câmera do Celular** (seletor Modo A direto vs. Modo B via RPi + campo de IP/URL da câmera);
   - **Cronômetro visual em milissegundos** ao lado do quadro da câmera para medir a latência visual *glass-to-glass* filmando a própria tela com o celular.
3. `esp32_rov_rpi/esp32_rov_rpi.ino`: firmware pronto para o ESP32 com o esquema exato dos 8 LEDs (compatível com o que você já testou no desktop).
4. `scripts` `.sh` de inicialização na Raspberry Pi e no Desktop.

---

## 7. Pontos para Confirmar Antes de Gerar os Códigos

Para gerar os scripts já ajustados ao seu cenário real:
1. O seu celular é **Android** ou **iPhone**? *(No Android, usar o app **IP Webcam** em `http://IP:8080/video` evita qualquer problema de certificado HTTPS; se preferir não instalar app, podemos gerar servidor HTTPS com página de câmera própria.)*
2. Você já sabe o **IP da Raspberry Pi** na rede do roteador e se ela já tem **`python3`** e **`pyserial`** instalados?
