# Teste Direto no Desktop Ubuntu (Somente PC + ESP32 via USB)

Esta pasta reúne todos os arquivos independentes para plugar o **ESP32 direto neste computador Ubuntu**, gravar o código Arduino e testar pela interface HTML no navegador (sem notebook externo e sem Raspberry Pi).

---

## 1. Arquitetura e Diagrama de Comunicação

Como navegadores como o Firefox não acessam diretamente a porta USB (`/dev/ttyUSB0`), o script Python ([ponte_usb_desktop.py](ponte_usb_desktop.py)) atua como ponte local traduzindo requisições **HTTP/JSON** da interface para comandos **Serial UART (`115200 bps`)** no ESP32.

```mermaid
flowchart LR
    subgraph NAV["Navegador Web (interface_teste_esp32.html)"]
        UI["Botoes Direcionais e Teclado W/A/S/D"]
        MED["Medidor Ida e Volta + Console JSON"]
    end

    subgraph PY["Ponte Python USB/HTTP (ponte_usb_desktop.py - 127.0.0.1:8090)"]
        HTTP["DesktopHTTPHandler\nGET /api/state (10 Hz) | POST /api/action"]
        CTRL["DesktopControleEstado\nHeartbeat 10 Hz + Espelho de Estado"]
        SER["ESP32DesktopBridge\npyserial 115200 bps + Thread Leitura"]
    end

    subgraph ESP["ESP32 Fisico (/dev/ttyUSB0 - esp32_rov_desktop.ino)"]
        RX["Parser Serial Nao-Bloqueante + Filtro SEQ"]
        FSM["Maquina de Estados (Estados 0 a 4)\nWatchdog 1,50 s + 8 LEDs Protoboard"]
        SIM["Simulador Virtual\nPWMs (1100-1900 us) + Sensores Ficticios"]
    end

    UI -->|"POST /api/action (SEND_CMD / SET_FAULT)"| HTTP
    HTTP -->|"GET /api/state (telemetria + raw_json)"| MED
    HTTP <--> CTRL
    CTRL <--> SER
    SER -->|"USB TX: CMD:SEQ=... / HB:SEQ=..."| RX
    RX --> FSM
    FSM --> SIM
    SIM -->|"USB RX: JSON (CMD_ACK / TELEMETRIA)"| SER
```

---

## 2. Passo a Passo de um Comando (Ida e Volta)

Quando você aperta **⬆️ Cima (`W`)** no computador, o pacote percorre exatamente este ciclo para medir o tempo real de ida e volta e atualizar os sensores fictícios:

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operador (Firefox / PC)
    participant UI as interface_teste_esp32.html
    participant Py as ponte_usb_desktop.py
    participant ESP as ESP32 (/dev/ttyUSB0)

    Op->>UI: Pressiona CIMA (W)
    Note over UI: Marca t0 = performance.now()
    UI->>Py: POST /api/action {action: SEND_CMD, botao: CIMA, surge: 45}
    Note over Py: Incrementa seq e marca t0 USB (perf_counter)
    Py->>ESP: CMD:SEQ=N,BTN=CIMA,S=45.0,W=0.0,H=0.0,Y=0.0,RTT=5,VID=40
    Note over ESP: Valida SEQ anti-replay, calcula PWM=[1680,1680,1500],<br/>atualiza sensores e acende LED W (D22) + LED Verde (D2)
    ESP-->>Py: {"tipo":"CMD_ACK","seq_echo":N,"esp_proc_us":403,"output_acao":"AVANCANDO..."}
    Note over Py: Calcula rtt_usb_ms (t_chegada - t0)
    Py-->>UI: JSON {origem: ESP32_USB_REAL, rtt_usb_ms, esp_proc_us, output_acao, pwm_us}
    Note over UI: Calcula rttTotalMs = performance.now() - t0<br/>e exibe no card Ida e Volta Total

    loop A cada 100 ms (10 Hz) em segundo plano
        Py->>ESP: HB:SEQ=M,RTT=5,VID=40 (ou silencia em FAULT_CMD_ONLY)
        ESP-->>Py: {"tipo":"TELEMETRIA","estado":...,"depth_m":...}
        UI->>Py: GET /api/state
        Py-->>UI: Atualiza sensores, estado FSM e console JSON cru
    end
```

---

## 3. Detalhes de Cada Camada

### 3.1 Interface HTML ([interface_teste_esp32.html](interface_teste_esp32.html))
- **Comunicação com o Python:** faz *polling* em `GET /api/state` a cada `100 ms` e envia ações via `POST /api/action`.
- **Medição de Latência:** mede o **Tempo Total de Ida e Volta** no navegador (`rttTotalMs`) e exibe também o trecho isolado da USB (`rtt_usb_ms`) e o processamento interno dentro do chip (`esp_proc_us`, medido com `micros()` no ESP32).
- **Atalhos de Teclado:** `W`/`↑` (`CIMA`), `S`/`↓` (`BAIXO`), `A`/`←` (`ESQUERDA`), `D`/`→` (`DIREITA`), `Q` (`SUBIR`), `E` (`DESCER`) e `Espaço` (`PARAR`).
- **Espelho dos 8 LEDs da Protoboard:** exibe na tela o estado em tempo real dos LEDs `W, A, S, D, Q, E, Verde` e `Vermelho` com seus respectivos pinos.
- **Observação sobre o Firefox:** quando conectada via **Ponte Python USB (porta `8090`)**, a página oculta o botão de *WebSerial* porque o Python já está conectado ao `/dev/ttyUSB0` pelo sistema operacional (funcionando normalmente no Firefox e em qualquer navegador).

### 3.2 Ponte Python ([ponte_usb_desktop.py](ponte_usb_desktop.py))
- **`ESP32DesktopBridge`:** abre `/dev/ttyUSB*` ou `/dev/ttyACM*` em `115200 bps`, aguarda `1,6 s` após o reset inicial da placa e envia `AUTO_HB:0` para colocar o ESP32 sob controle externo (`REAL_EXTERNO`). Usa `threading.Condition` para acordar imediatamente assim que o ESP32 responde ao `seq_echo` esperado.
- **`DesktopControleEstado`:** envia `HB:SEQ=...` a `10 Hz` pela *thread* `_loop_hb`. Quando você clica em **⚠️ Cortar Sinal (`FAULT_CMD_ONLY`)** ou **✂️ Simular Corte de Cabo (`FAULT_UMBILICAL_CUT`)**, essa *thread* pausa o envio de heartbeats para forçar o disparo real do Watchdog no ESP32 físico.
- **`DesktopHTTPHandler`:** servidor `ThreadingHTTPServer` escutando em `127.0.0.1:8090` (porta ajustável com `--port`). Também aceita `--self-test` para validar a lógica sem placa conectada.

### 3.3 Firmware ESP32 ([esp32_rov_desktop.ino](esp32_rov_desktop/esp32_rov_desktop.ino))
- **Protocolo Serial (terminado em `\n`):**
  - Da ponte Python: `CMD:SEQ=...,BTN=...,S=...,W=...,H=...,Y=...,RTT=...,VID=...`, `HB:SEQ=...,RTT=...,VID=...`, `AUTO_HB:0` / `AUTO_HB:1`, `FAULT_CMD_ONLY`, `FAULT_VIDEO_FREEZE`, `FAULT_UMBILICAL_CUT`, `LINK_OK`, `CONFIRM_RESUME`, `INJECT_OLD_SEQ:<seq>`.
  - Direto pelo Monitor Serial (`115200 bps`, `Newline`): `CIMA`/`W`, `BAIXO`/`S`, `ESQ`/`A`, `DIR`/`D`, `SUBIR`, `DESCER`, `PARAR`/`PING`, `DROP`, `VIDEO_OK`, `RETOMAR`.
- **Saída JSON enviada ao PC:** inclui `tipo` (`BOOT_OK`, `CMD_ACK`, `HB_ACK`, `TELEMETRIA`, `SEQ_DROP`, `RETOMADA_OK`), `seq_echo`, `esp_proc_us`, `botao`, `output_acao`, `estado` (`0` a `4`), `pwm` (`[esq, dir, vert]`), o objeto `leds` (`{"W":...,"A":...,"S":...,"D":...,"Q":...,"E":...,"verde":...,"vermelho":...}`) e os sensores fictícios (`depth_m`, `heading_deg`, `pitch_deg`, `temp_agua_c`, `bateria_v`, `corrente_a`).
- **Teste de Boot (`testarSequenciaBootLeds()`):** ao ligar ou resetar o ESP32, pisca os 8 LEDs em sequência rápida (`60 ms` cada) para confirmar que toda a protoboard está conectada corretamente.
- **Máquina de Estados e LEDs da Protoboard:**
  - **6 LEDs Direcionais:** `D22 (W)`, `D18 (A)`, `D19 (S)`, `D21 (D)`, `D5 (Q)` e `D4 (E)`. No **Estado 2 (Failsafe Rota 8)**, o LED **`S` (`D19`) acende sozinho por `4,50 s`** mostrando visualmente o recuo seguro automático.
  - **Semáforo Verde (`D2`) e Vermelho (`D23`):**
    - `Estado 0 (OCC_MACAE_NOMINAL)`: **Verde FIXO** + Vermelho apagado (link OK, aceita `W/A/S/D/Q/E`).
    - `Estado 1 (DEGRADACAO_HOVER)`: **Verde e Vermelho piscam lento (`300 ms`) juntos** (alerta de vídeo congelado/latência; avanço bloqueado).
    - `Estado 2 (FAILSAFE_ROTA8_RECUO)`: Verde apagado + **Vermelho pisca rápido (`120 ms`)** + `S` aceso `4,50 s` (autoridade revogada após `1,50 s`).
    - `Estado 3 (ESP32_AUTONOMO_LOCAL)`: Verde apagado + **Vermelho FIXO** (cabo cortado ou blackout $\ge 15\text{ s}$).
    - `Estado 4 (AGUARDANDO_CONFIRMACAO)`: **Verde pisca (`400 ms`) + Vermelho FIXO** (link voltou, mas travado aguardando clique em **Confirmar Retomada**).

---

## 4. Esquema de Ligação na Protoboard (Aviso Crítico sobre `RX0` e `TX0`)

> **⚠️ Por que `RX0` (GPIO 3) e `TX0` (GPIO 1) NÃO podem ser usados com USB ativa?**
> Na placa ESP32 DevKit, os pinos `RX0` e `TX0` estão conectados fisicamente ao chip conversor USB-Serial (`CP2102`/`CH340`) usado por `115200 bps` para conversar com este PC. Configurar `RX0` e `TX0` como saídas GPIO cortaria a comunicação com o computador.
> **Ajuste de 2 jumpers (mesma lateral da placa, logo abaixo do `D5`):** mude apenas a letra **`E`** de `RX0` $\rightarrow$ **`D4`** e o **LED Verde** de `TX0` $\rightarrow$ **`D2`**.

| Pino no ESP32 | Função / Tecla | Observação |
| :--- | :--- | :--- |
| **`D22`** | LED **`W`** (Cima / Frente) | Mantém seu esquema original |
| **`D18`** | LED **`A`** (Esquerda / Yaw -) | Mantém seu esquema original |
| **`D19`** | LED **`S`** (Baixo / Ré + Failsafe) | Mantém seu esquema original |
| **`D21`** | LED **`D`** (Direita / Yaw +) | Mantém seu esquema original |
| **`D5`**  | LED **`Q`** (Subir / Heave -) | Mantém seu esquema original |
| **`D4`** *(era `RX0`)* | LED **`E`** (Descer / Heave +) | **Mover jumper de `RX0` para `D4`** |
| **`D2`** *(era `TX0`)* | **Indicador LED Verde** (Saúde / Link) | **Mover jumper de `TX0` para `D2`** (espelha LED onboard) |
| **`D23`** | **Indicador LED Vermelho** (Alarme / Trava) | Mantém seu esquema original |

*(Ligação elétrica recomendada na protoboard: `Pino ESP32 -> Resistor 220 Ω a 330 Ω -> Ânodo (+) do LED -> Cátodo (-) do LED -> GND comum do ESP32`.)*

---

## 5. Arquivos desta Pasta

| Arquivo | Função |
| :--- | :--- |
| [esp32_rov_desktop.ino](esp32_rov_desktop/esp32_rov_desktop.ino) | Firmware virtual do ESP32 (sem necessidade de motores ou sensores físicos). |
| [01_configurar_usb_ubuntu.sh](01_configurar_usb_ubuntu.sh) | Script único (`sudo`) para liberar grupo `dialout` e tratar conflito com `brltty` no Ubuntu. |
| [02_upload_esp32.sh](02_upload_esp32.sh) | Compila e grava o firmware no ESP32 via `arduino-cli` (`--monitor` opcional). |
| [03_iniciar_teste_desktop.sh](03_iniciar_teste_desktop.sh) | Inicia `ponte_usb_desktop.py` na porta `8090` e abre o navegador em `http://localhost:8090`. |
| [ponte_usb_desktop.py](ponte_usb_desktop.py) | Ponte `pyserial` (`115200 bps`) ↔ servidor HTTP local + emulador fallback. |
| [interface_teste_esp32.html](interface_teste_esp32.html) | Interface web interativa com controle direcional, tempos de ida/volta e console JSON cru. |

---

## 6. Como Rodar e Dicas Práticas

### Passo 1 — Permissão USB no Ubuntu (somente na primeira vez)
```bash
bash teste_desktop_esp32/01_configurar_usb_ubuntu.sh
```
*(Se você acabou de ser adicionado ao grupo `dialout`, encerre a sessão e entre novamente no Ubuntu.)*

### Passo 2 — Plugar o ESP32 no Cabo USB de Dados e Gravar o Código
```bash
bash teste_desktop_esp32/02_upload_esp32.sh
```

### Passo 3 — Iniciar a Ponte e Abrir a Interface HTML
```bash
bash teste_desktop_esp32/03_iniciar_teste_desktop.sh
```

### Dicas Rápidas de Operação
- **Saindo do Failsafe (Estados `2`, `3` ou `4`):** clique em **✅ Link Normal**, aguarde `3 segundos` até o botão verde **🔓 CONFIRMAR RETOMADA DE AUTORIDADE** ser habilitado e clique nele para devolver o controle ao `ESTADO 0`.
- **Antes de regravar o ESP32 (`02_upload_esp32.sh`):** se o terminal com `03_iniciar_teste_desktop.sh` estiver aberto, encerre-o antes com `Ctrl+C` para liberar a porta `/dev/ttyUSB0` ao gravador `esptool`.
