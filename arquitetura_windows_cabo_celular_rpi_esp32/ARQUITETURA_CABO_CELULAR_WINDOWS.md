# Documentação Didática e Arquitetura Completa: OCC Windows + WireGuard + SD-WAN (Cabo + Satélite) + Câmera USB + RPi 3 + ESP32

**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**  
Pasta do Projeto: `arquitetura_windows_cabo_celular_rpi_esp32/`

Este documento apresenta de forma **didática, completa e rastreável ao código-fonte**:
1. O papel físico de cada equipamento na bancada e sua equivalência offshore real na BRS;
2. O **fluxo fim a fim dividido em 5 Etapas da Arquitetura**, explicando **cada tecnologia utilizada**, **por que ela foi escolhida**, **como funciona** e **exatamente qual arquivo/função a implementa**;
3. A matriz rápida **Tecnologia × Etapa × Código Implementador**;
4. O passo a passo prático de inicialização e demonstração para o Pitch.

---

## 1. Papel de Cada Equipamento (Bancada ↔ Mundo Real Offshore BRS)

| Equipamento na Bancada | Onde Conecta | Zona / Papel no Mundo Real Offshore (BRS) |
| :--- | :--- | :--- |
| **Laptop Windows + Adaptador USB-RJ45** | USB-RJ45 (Cabo) + Wi-Fi (Celular 1) + Túnel `rov_occ_windows` (`10.88.0.1`) | **Etapa 1 — Zona 1 (OCC Macaé em Terra):** console do piloto executando o painel `cockpit_occ_windows.html`, medindo RTT, P50/P95 e chaveando rotas. |
| **Cabo de Rede RJ45 Direto** | Adaptador USB-RJ45 (`192.168.50.1`) ↔ `eth0` do RPi 3 (`192.168.50.2`) | **Etapa 2 — Rota 1 (Cabo / Fibra Submarina Direta):** enlace primário determinístico de ultrabaixa latência (`Meta ideal ≤ 100 ms`). |
| **Celular 1 (Só Hotspot Wi-Fi)** | Conecta o Wi-Fi do Windows e o `wlan0` do RPi 3 | **Etapa 2 — Rota 2 (Satélite LEO / Starlink):** enlace sem fio independente para subida do vídeo pesado na Rota 4 (`Teto SLA ≤ 150 ms`); em **Auto SD-WAN**, se o Satélite cair, o sistema migra tudo automaticamente para operar **exclusivamente pela Fibra**! |
| **Túnel VPN WireGuard (`wg0`)** | `10.88.0.1/24` (Windows) ↔ `10.88.0.2/24` (RPi 3 `:51820/udp`, `MTU 1420`) | **Etapa 3 — Segurança Cibernética WAN:** túnel criptografado *Kernel-to-Kernel* (`ChaCha20-Poly1305`) protegendo comandos e vídeo sem degradar a latência (`< 1 ms`). |
| **Celular 2 (Só Cabo USB no RPi 3)** | Cabo USB ↔ Porta USB do RPi 3 (`usb0`) | **Etapa 4 — Câmera Submarina do ROV:** dedicado 100% à captura de vídeo ao vivo via **IP Webcam (`:8080`)** ou **Larix Broadcaster SRT (`:9000`)**, sem disputar Wi-Fi. |
| **Raspberry Pi 3** | Recebe Cabo (`eth0`), Wi-Fi (`wlan0`), Túnel (`wg0`), Câmera (`usb0`) e ESP32 | **Etapa 4 — Zona 3/4 (Navio RSV / Computador de Borda SD-WAN):** segrega Servidor de Controle (`:8095`) e Servidor de Vídeo (`:8096`), vigia watchdogs e ponteia a serial. |
| **ESP32 + 8 LEDs** | Cabo USB Serial no RPi 3 (`/dev/ttyUSB0` a `115200 bps`) | **Etapa 5 — ROV Submerso no Fundo do Mar:** executa malha de controle a `50 Hz`, aciona os 8 LEDs (`W, A, S, D, Q, E, Verde, Vermelho`), filtra pacotes atrasados (`SEQ`) e assume a **Rota 8 (`< 5 ms`)**. |

---

## 2. Diagrama Completo da Arquitetura e das 5 Etapas

```mermaid
flowchart LR
    subgraph E1["ETAPA 1 · OCC Macaé (Laptop Windows)"]
        UI["Navegador: cockpit_occ_windows.html\n• Auto Failover Satélite ➔ Só Fibra\n• KPIs P50/P95 + Telemetria ROV 10 Hz"]
        WGC["🔐 Serviço WireGuard Windows\n10.88.0.1/24 (MTU 1420)"]
        ADAP["🔌 USB-RJ45\n192.168.50.1/24"]
        WWIN["📶 Placa Wi-Fi\nRede Hotspot"]
        UI --> WGC
        UI --> ADAP
        UI --> WWIN
    end

    subgraph E2E3["ETAPAS 2 e 3 · SD-WAN Multi-Caminho + VPN WireGuard"]
        TUN["🔒 Túnel Criptografado WireGuard\nChaCha20-Poly1305 · UDP :51820\nOverhead O_WG = 60 B (MTU 1420)"]
        CABO["🔌 ROTA 1: Cabo RJ45 Direto\n192.168.50.x (Sem Gateway!)\nMeta Ideal <= 100 ms"]
        SAT["🛰️ ROTA 2: Celular 1 Hotspot\nSimula Satélite LEO / Starlink\nTeto SLA <= 150 ms"]
        WGC <-->|"Pacotes Cifrados"| TUN
        ADAP <--> CABO
        WWIN <--> SAT
    end

    subgraph E4["ETAPA 4 · Navio RSV / Borda (Raspberry Pi 3)"]
        WGS["wg0 (10.88.0.2/24)\nwg_kernel_ctl.py (AF_NETLINK)"]
        ETH["eth0 (192.168.50.2)"]
        WLAN["wlan0 (IP Hotspot)"]
        CTRL["Servidor Controle :8095\nHTTP/1.1 Keep-Alive + TCP_NODELAY\nQoS IPTOS_LOWDELAY + CORS"]
        VID["Servidor Vídeo :8096\nMJPEG Isolado (~22 FPS)\nLatest-Frame + Watchdog 650 ms"]
        TUN <--> WGS
        CABO <--> ETH
        SAT <--> WLAN
        WGS --- CTRL
        WGS --- VID
        ETH --- CTRL
        ETH --- VID
        WLAN --- CTRL
        WLAN --- VID
    end

    subgraph E5["ETAPA 5 · ROV Submerso (Câmera USB + ESP32)"]
        CAM["📷 Celular 2 — SÓ CÂMERA\nUSB Tethering (usb0)\nIP Webcam :8080 / Larix SRT :9000"]
        ESP["💡 ESP32 + 8 LEDs (/dev/ttyUSB0)\n50 Hz · Anti-Replay SEQ\nFSM 5 Estados + Rota 8 (< 5 ms)"]
    end

    CAM -->|"USB Exclusivo"| VID
    CTRL <-->|"Serial 115200 bps\nlatency_timer = 1 ms"| ESP
```

---

## 3. Explicação Didática das Tecnologias por Etapa e Onde Estão no Código

### Etapa 1 — Console em Terra (OCC Macaé no Laptop Windows)

1. **Interface Web Reativa Zero-Dependência (`HTML5 + CSS Grid + JavaScript Nativo`):**
   - **Como funciona:** roda inteiramente no navegador sem frameworks pesados nem bibliotecas externas da internet (funciona 100% *offline* em qualquer bancada de Pitch). Divide a operação em 3 colunas limpas: *Conexões & Rotas (incluindo VPN WireGuard)*, *Vídeo, KPIs & Telemetria Submarina em Tempo Real* e *Pilotagem & Contingência*.
   - **Onde está no código:** [`cockpit_occ_windows.html`](cockpit_occ_windows.html) (estrutura visual e motor JS).
2. **Sondagem Ativa de Alcance Multi-Rota e Proteção de Aba em Segundo Plano:**
   - **Como funciona:** o navegador testa a cada `2,2 s` (`350 ms` de timeout via `AbortController`) quais IPs do Raspberry Pi são realmente alcançáveis a partir do Windows no momento (`wg0` `10.88.0.2`, Cabo/Fibra `192.168.50.2` e Hotspot Satélite `wlan0`). Se o Satélite cair, `sondarAlcanceRotas()` e `tratarErroStreamVideo()` comutam imediatamente o stream de vídeo e a operação **exclusivamente para a Fibra (`wg0` / `eth0`)**. Além disso, o evento `visibilitychange` avisa imediatamente o servidor (`vis=0`) quando o operador troca de janela, evitando falsos disparos de perda de link.
   - **Onde está no código:** funções `sondarAlcanceRotas()`, `tratarErroStreamVideo()`, `obterAlvoControle()`, `obterUrlVideoDesejada()` e listener `visibilitychange` em [`cockpit_occ_windows.html`](cockpit_occ_windows.html).
3. **Estatística em Tempo Real (`RTT`, `P50`, `P95`), Cronômetro *Glass-to-Glass* e Telemetria Submarina (`10 Hz`):**
   - **Como funciona:** cada comando mede o tempo real de ida e volta (`performance.now()`) até a confirmação física do ESP32 (`CMD_ACK`), mantendo janela deslizante de 120 amostras para calcular **P50** e **P95** frente à meta `≤ 100 ms` e ao teto `≤ 150 ms`. Abaixo dos KPIs, o painel exibe em tempo real a **Telemetria Submarina do ROV** vinda do ESP32: **Profundidade e Setpoint (`m`)**, **Rumo e Pitch (`°`)**, **Tensão/Corrente e Temperatura da Água (`V · A · °C`)** e **Pulsos PWM dos Propulsores (`1100–1900 µs`)**.
   - **Onde está no código:** funções `calcP50P95Local()`, `enviarBotao()`, `renderizar()` e `loopCronometro()` em [`cockpit_occ_windows.html`](cockpit_occ_windows.html) + `calcular_p50_p95()` em [`rpi_servidor_borda.py`](rpi_servidor_borda.py).

---

### Etapa 2 — Enlaces WAN Independentes e Motor SD-WAN (Cabo + Satélite LEO)

1. **Rede Ponto a Ponto por Cabo Direto *Sem Gateway Padrão* (`192.168.50.0/24`):**
   - **O problema que resolve:** quando se conecta um cabo Ethernet no Windows definindo um *Gateway Padrão* sem haver internet naquele cabo, o Windows tenta mandar todo o tráfego de internet pelo cabo e derruba a navegação do Wi-Fi.
   - **Como foi implementado:** no Raspberry Pi, a porta `eth0` recebe `192.168.50.2/24` com `ipv4.never-default yes` (NetworkManager) / `nogateway` (`dhcpcd`) e um servidor DHCP local (`dnsmasq`) configurado com **opções 3 (Gateway) e 6 (DNS) vazias**. No Windows, o adaptador USB-RJ45 recebe `192.168.50.1/24` sem gateway, mantendo o Wi-Fi 100% livre e simultâneo!
   - **Onde está no código:** [`configurar_cabo_direto_rpi.sh`](configurar_cabo_direto_rpi.sh) (no RPi 3) e [`01_configurar_cabo_direto_windows.ps1`](01_configurar_cabo_direto_windows.ps1) (no Windows).
2. **Roteamento SD-WAN Assimétrico (Rota 4) e *Hot Failover* Automático (`Auto SD-WAN`):**
   - **Como funciona:** como cada meio físico possui seu próprio IP no RPi 3 (`eth0` / `wg0` vs. `wlan0`), a **Rota 4 Assimétrica** despacha comandos (`POST /api/action` na porta `:8095`) pela **Fibra + WireGuard (`10.88.0.2` / `192.168.50.2`)** enquanto consome o stream pesado de vídeo (`GET /video_feed` na porta `:8096`) pelo **Wi-Fi do Celular Satélite (`wlan0`)**! No modo **Auto SD-WAN**, **se o Satélite cair**, o painel detecta a queda imediatamente e migra o vídeo para operar **exclusivamente pela Fibra (`⚡ Failover ➔ Só Fibra`)** sem interromper a pilotagem (mantendo também proteção reversa caso o cabo sofra falha enquanto o Satélite estiver ativo).
   - **Onde está no código:** `tratarErroStreamVideo()`, `apiPost()` e `obterUrlVideoDesejada()` em [`cockpit_occ_windows.html`](cockpit_occ_windows.html); `_ler_carrier_linux()`, `MonitorRedeESistemaRPi` e `CoordenadorBordaRPi.registrar_heartbeat_occ()` em [`rpi_servidor_borda.py`](rpi_servidor_borda.py).
3. **Emulação de Distância Offshore (Aplicação e Kernel `tc netem`):**
   - **Como funciona:** permite testar na bancada os atrasos e jitters reais das rotas marítimas (`~44 ms` na Fibra/Cabo vs. `~110 ms` no Satélite LEO) tanto via chave no painel (descontando automaticamente o tempo serial local para precisão do RTT) quanto diretamente nas filas de pacotes do Kernel Linux (`tc qdisc ... netem`).
   - **Onde está no código:** `PERFIS_ROTAS` e `calcular_atraso_comando_s()` em [`rpi_servidor_borda.py`](rpi_servidor_borda.py) + [`configurar_tc_netem_rpi.sh`](configurar_tc_netem_rpi.sh).

---

### Etapa 3 — Segurança Cibernética WAN (Túnel VPN WireGuard Kernel-to-Kernel)

1. **Túnel Criptografado WireGuard (`10.88.0.1/24 ↔ 10.88.0.2/24`, UDP `:51820`, `MTU = 1420`):**
   - **Como funciona:** encapsula os pacotes IP entre o OCC (Windows) e o Navio RSV (Raspberry Pi 3) usando criptografia moderna **ChaCha20-Poly1305**, troca de chaves **Curve25519** e chave simétrica adicional (**PSK**). Ajusta o `MTU = 1420 bytes` (compensando os `60 bytes` de cabeçalho WireGuard IPv4/UDP para evitar fragmentação de quadros de vídeo) e opera em **Split-Tunnel (`AllowedIPs = 10.88.0.0/24`)**, permitindo comparar ao vivo no painel o tráfego com e sem VPN em 1 clique!
   - **Onde está no código:** [`04_configurar_wireguard.ps1`](04_configurar_wireguard.ps1) (gera as chaves via `wg.exe`, cria `rov_occ_windows.conf` e instala o serviço Windows `WireGuardTunnel$rov_occ_windows`) e [`configurar_wireguard_rpi.sh`](configurar_wireguard_rpi.sh) (cria a interface `wg0` e o serviço `rov-wireguard.service` no RPi 3).
2. **Controlador WireGuard Nativo via *Generic Netlink* em Python Puro (Zero Dependência Externa):**
   - **O problema real resolvido:** em campo/auditório o Raspberry Pi pode estar sem internet para usar `apt-get`, ou os pacotes `.deb` externos podem exigir versões diferentes da biblioteca C (`glibc`).
   - **Como foi implementado:** escrevemos um controlador em Python puro (usando apenas `socket`, `struct` e `base64` da biblioteca padrão) que abre um socket `AF_NETLINK` (`NETLINK_GENERIC = 16`) e envia as estruturas binárias `WG_CMD_SET_DEVICE` e `WG_CMD_GET_DEVICE` **diretamente ao módulo `wireguard.ko` nativo do Kernel Linux**! Isso garante funcionamento 100% *offline* em qualquer Raspberry Pi OS e permite ao servidor ler o tempo exato do último *handshake* criptográfico.
   - **Onde está no código:** [`wg_kernel_ctl.py`](wg_kernel_ctl.py) (funções `configurar_wg()` e `consultar_status_wg()`) + leitura de `wg0` em `MonitorRedeESistemaRPi._coletar_interfaces_ip()` ([`rpi_servidor_borda.py`](rpi_servidor_borda.py)).

---

### Etapa 4 — Computador de Borda no Navio RSV e Câmera Isolada (Raspberry Pi 3 + Celular 2)

1. **Segregação Física de Servidores HTTP (`:8095` Controle vs. `:8096` Vídeo) + QoS:**
   - **O problema que resolve (*Head-of-Line Blocking*):** se comandos de `80 bytes` dividissem a mesma conexão ou fila de um quadro de vídeo de `40 KB`, o comando ficaria preso atrás da imagem.
   - **Como foi implementado:** `rpi_servidor_borda.py` sobe duas instâncias independentes de `ThreadingRPiServer`:
     - **Porta `:8095` (Controle):** ativa `HTTP/1.1 Keep-Alive` (reaproveita a conexão TCP já aberta sem repetir *3-way handshake*), `disable_nagle_algorithm = True` (`TCP_NODELAY`, envia os bytes na hora sem bufferizar), marcação **QoS `IP_TOS = 0x10` (`IPTOS_LOWDELAY`)** para prioridade máxima na fila de rede, e cabeçalhos `CORS` + `Access-Control-Allow-Private-Network: true`.
     - **Porta `:8096` (Vídeo):** transmite o stream `multipart/x-mixed-replace` isolado com limitador de cadência (`~22 FPS`) e descarte de quadros antigos (*Latest-Frame-Only*), impedindo *bufferbloat*.
   - **Onde está no código:** classes `ThreadingRPiServer`, `ServidorBordaHTTPHandler` e `GerenciadorCameraCelular` em [`rpi_servidor_borda.py`](rpi_servidor_borda.py).
2. **Ingestão Dedicada da Câmera via USB Tethering (`usb0`) e Watchdog de Vídeo (`650 ms`):**
   - **Como funciona:** o Celular 2 entrega vídeo exclusivamente pelo cabo USB (`usb0` / `rndis_host`, detectado mesmo no estado operacional `UNKNOWN` do Linux) via **IP Webcam (`:8080/video`)** ou **Larix Broadcaster SRT (`:9000` via FFmpeg `-fflags nobuffer -flags low_delay`)**. Uma rotina verifica continuamente a idade do último quadro JPEG recebido (`idade_ms < 650 ms`): se o vídeo congelar por `≥ 650 ms`, o servidor envia `VID=1850` ao ESP32, acionando imediatamente o **Estado 1** (bloqueio de avanço às cegas).
   - **Onde está no código:** `GerenciadorCameraCelular._loop_http_mjpeg()`, `_loop_ffmpeg_pipe()`, `metricas()` e `CoordenadorBordaRPi._video_esta_congelado()` em [`rpi_servidor_borda.py`](rpi_servidor_borda.py).

---

### Etapa 5 — Controladora de Tempo Real no ROV e Contingência Autônoma (ESP32 + 8 LEDs)

1. **Ponte Serial USB Determinística (`115200 bps`), `low_latency` e Anti-Reset (`DTR/RTS`):**
   - **Como funciona:** gerencia `/dev/ttyUSB0` (chip CP2102/CH340) com trava exclusiva de arquivo (`fcntl.flock`), ajusta `/sys/bus/usb-serial/devices/ttyUSB0/latency_timer` para `1 ms`, lê bytes imediatamente via `in_waiting` com `timeout = 2 ms` (eliminando esperas de buffer), limpa bytes residuais do bootloader em `74880 bps` antes de decodificar JSON, envia `\nSESSION_INIT` com auto-retry em caso de falha pontual e evita colisão entre `HB:` e `CMD:` usando trava atômica `_tx_seq_lock`. Caso necessário, `hard_reset_esp32()` aplica pulso controlado em `RTS` mantendo `DTR=False` para reiniciar o ESP32 sem prendê-lo em modo de gravação.
   - **Onde está no código:** classe `ESP32Bridge` (linhas `600–960`) e ação `SEND_CMD` em [`rpi_servidor_borda.py`](rpi_servidor_borda.py).
2. **Malha de Controle `50 Hz`, Filtro *Anti-Replay* (`SEQ`) e Máquina de 5 Estados / Rota 8 (`< 5 ms`):**
   - **Como funciona:** o microcontrolador ESP32 executa um laço não-bloqueante a cada `20 ms` (`50 Hz`):
     - **Filtro *Anti-Replay* (`SEQ`):** todo comando carrega um número sequencial monotônico (`SEQ`). Se um pacote atrasado de uma rota lenta chegar depois de um pacote mais novo (`seq <= ultimoSeqAceito`), o ESP32 o descarta em `< 200 µs` (`SEQ_DROP`), impedindo movimentos fantasma durante failovers!
     - **FSM de 5 Estados e Rota 8:**
       - `Estado 0 (OCC_MACAE_NOMINAL)`: LED Verde fixo; propulsores `W, A, S, D, Q, E` liberados.
       - `Estado 1 (DEGRADACAO_HOVER)`: vídeo congelado (`> 650 ms`) ou latência acima do SLA (`> 150 ms`); pisca Verde+Vermelho e bloqueia manobras de risco.
       - `Estado 2 (FAILSAFE_ROTA8_RECUO)`: perda total de comunicação com Macaé por `≥ 1,50 s`; revoga autoridade remota (`autoridadeRevogada = true`), pisca LED Vermelho rápido e **aciona autonomamente o LED `S` (Ré a `-35%`) por `4,50 s`** em malha fechada local (`< 5 ms`), estacionando depois em segurança.
       - `Estado 3 (ESP32_AUTONOMO_LOCAL)`: perda prolongada (`≥ 15 s`) ou corte simulado do cabo umbilical; mantém neutro autônomo no fundo.
       - `Estado 4 (AGUARDANDO_CONFIRMACAO)`: após o sinal voltar e permanecer estável por `3,00 s`, o ROV **não volta a se mover sozinho** — aguarda o clique humano explícito em **`🔓 CONFIRMAR RETOMADA DE CONTROLE`** (`CONFIRM_RESUME`).
   - **Onde está no código:** [`esp32_rov_final/esp32_rov_final.ino`](esp32_rov_final/esp32_rov_final.ino) (`atualizarMaquinaEstados()`, `processarComando()`, `atualizarLedsProtoboard()` e `loop()`).

---

## 4. Tabela-Resumo Geral: Tecnologia × Etapa × Arquivo Implementador

| Tecnologia / Mecanismo | Etapa da Arquitetura | Arquivo(s) e Funções Principais |
| :--- | :--- | :--- |
| **Painel Simplificado, Telemetria 10 Hz, KPIs P50/P95 e Cronômetro** | Etapa 1 (OCC Windows) | [`cockpit_occ_windows.html`](cockpit_occ_windows.html) (`renderizar`, `enviarBotao`, `calcP50P95Local`, `loopCronometro`) |
| **Sonda Multi-IP e *Hot Failover* (Satélite ➔ Só Fibra / Bidirecional)** | Etapas 1 e 2 (OCC / SD-WAN) | [`cockpit_occ_windows.html`](cockpit_occ_windows.html) (`sondarAlcanceRotas`, `tratarErroStreamVideo`, `obterUrlVideoDesejada`, `apiPost`) |
| **Cabo Direto RJ45 Sem Gateway + DHCP `dnsmasq` Isolado** | Etapa 2 (Rota 1 Física) | [`configurar_cabo_direto_rpi.sh`](configurar_cabo_direto_rpi.sh) e [`01_configurar_cabo_direto_windows.ps1`](01_configurar_cabo_direto_windows.ps1) |
| **Emulação Offshore de Atraso/Jitter (`tc netem` e App)** | Etapa 2 (WAN Marítima) | [`configurar_tc_netem_rpi.sh`](configurar_tc_netem_rpi.sh) e `calcular_atraso_comando_s()` em [`rpi_servidor_borda.py`](rpi_servidor_borda.py) |
| **Túnel VPN WireGuard (`ChaCha20-Poly1305`, `MTU 1420`)** | Etapa 3 (Segurança WAN) | [`04_configurar_wireguard.ps1`](04_configurar_wireguard.ps1), [`configurar_wireguard_rpi.sh`](configurar_wireguard_rpi.sh) e `rov_occ_windows.conf` |
| **Controlador WireGuard Kernel *Generic Netlink* (`AF_NETLINK`)** | Etapa 3 (Kernel RPi 3) | [`wg_kernel_ctl.py`](wg_kernel_ctl.py) (`configurar_wg`, `consultar_status_wg`) |
| **Servidores Segregados `:8095` (`Keep-Alive`, `TCP_NODELAY`, QoS) e `:8096`** | Etapa 4 (Borda Navio RSV) | [`rpi_servidor_borda.py`](rpi_servidor_borda.py) (`ThreadingRPiServer`, `ServidorBordaHTTPHandler`) |
| **Receptor de Câmera USB (`usb0` IP Webcam / SRT) + Watchdog `650 ms`** | Etapa 4 (Vídeo Submarino) | [`rpi_servidor_borda.py`](rpi_servidor_borda.py) (`GerenciadorCameraCelular`, `_video_esta_congelado`) |
| **Ponte USB Serial `115200 bps` (`latency_timer=1ms` + Anti-Reset)** | Etapa 5 (Umbilical Topside-ROV) | [`rpi_servidor_borda.py`](rpi_servidor_borda.py) (`ESP32Bridge`, `hard_reset_esp32`) |
| **FSM de 5 Estados, Rota 8 (`< 5 ms`), *Anti-Replay* `SEQ` e 8 LEDs** | Etapa 5 (ROV Embarcado) | [`esp32_rov_final/esp32_rov_final.ino`](esp32_rov_final/esp32_rov_final.ino) |
| **Deploy, Sincronização SSH/SCP e Abertura Automática** | Operação / Automação | [`02_enviar_para_raspberry.ps1`](02_enviar_para_raspberry.ps1), [`03_iniciar_remoto_e_abrir_cockpit.ps1`](03_iniciar_remoto_e_abrir_cockpit.ps1), [`INICIAR_PAINEL_WINDOWS.bat`](INICIAR_PAINEL_WINDOWS.bat) |

---

## 5. Passo a Passo Rápido para Ligar e Operar na Bancada

1. **Conexões Físicas:**
   - **Cabo RJ45:** Adaptador USB-RJ45 no Windows ↔ `eth0` do Raspberry Pi 3;
   - **Celular 1 (Satélite):** Hotspot Wi-Fi ligado conectando o Wi-Fi do Windows e o `wlan0` do Raspberry Pi 3;
   - **Celular 2 (Câmera):** Cabo USB no Raspberry Pi 3 com *Tethering USB* ativo + app **IP Webcam** (*Iniciar servidor*);
   - **ESP32 + 8 LEDs:** Cabo USB no Raspberry Pi 3 (`/dev/ttyUSB0`).
2. **Configuração Inicial (1 única vez):**
   ```powershell
   # 1) Envia arquivos e configura IP 192.168.50.2 sem gateway no RPi 3:
   powershell -ExecutionPolicy Bypass -File .\02_enviar_para_raspberry.ps1

   # 2) (Se necessário fixar 192.168.50.1 no Windows):
   Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PWD\01_configurar_cabo_direto_windows.ps1`""

   # 3) Ativa o túnel criptografado WireGuard (10.88.0.1 <-> 10.88.0.2, MTU 1420):
   powershell -ExecutionPolicy Bypass -File .\04_configurar_wireguard.ps1 -RpiIp 192.168.50.2
   ```
3. **Iniciar o Servidor e Abrir o Cockpit (uso diário / Pitch):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\03_iniciar_remoto_e_abrir_cockpit.ps1 -RpiIp 192.168.50.2
   ```
   *(Ou dê dois cliques em [`INICIAR_PAINEL_WINDOWS.bat`](INICIAR_PAINEL_WINDOWS.bat)).* O script sincroniza automaticamente alterações do servidor/HTML e abre `http://10.88.0.2:8095` (túnel WireGuard) ou `http://192.168.50.2:8095` (Cabo Direto)!
