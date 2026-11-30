# Glossário Didático Procedural — Siglas e Termos do Projeto (Windows + WireGuard + Fibra + Satélite + Câmera)

**Para quem é leigo em tecnologia.** Este glossário está organizado em **ordem de dependência**: cada conceito usa apenas ideias já explicadas **antes** dele. Lendo de cima para baixo, nenhuma sigla aparece sem explicação prévia.

**Como cada verbete é organizado:**
- 📘 **O que é** — definição em português simples
- 🍕 **Analogia** — comparação com situações do dia a dia
- 🔧 **No nosso projeto** — onde aparece na bancada (`Windows + VPN WireGuard + USB-RJ45 + 2 Celulares + RPi 3 + ESP32`) ou no painel (`cockpit_occ_windows.html`)

---

## Mapa de Dependências (qual conceito prepara o próximo)

```mermaid
flowchart TD
    N1["Nível 1: Medidas<br/>bit, byte, ms, Mbps, KB/s"] --> N2["Nível 2: Qualidade da Rede<br/>latência, RTT, jitter, SLA, P50, P95"]
    N1 --> N3["Nível 3: Conexões Físicas<br/>IP, USB-RJ45, eth0, Hotspot Wi-Fi, Tethering USB, DHCP"]
    N3 --> N4["Nível 4: Conversa entre Programas<br/>pacote, TCP, porta, HTTP Keep-Alive, CORS, JSON"]
    N2 --> N5["Nível 5: Prioridade e Filas<br/>Head-of-Line Blocking, bufferbloat, QoS"]
    N4 --> N5
    N3 --> N6["Nível 6: SD-WAN e VPN WireGuard<br/>Fibra, Satélite LEO, Rota 4, Hot Failover, ChaCha20, MTU 1420"]
    N5 --> N6
    N1 --> N7["Nível 7: Vídeo Submarino<br/>FPS, MJPEG, SRT, Glass-to-Glass, Latest-Frame"]
    N4 --> N7
    N3 --> N8["Nível 8: Hardware e Telemetria<br/>Raspberry Pi 3, ESP32, 8 LEDs, PWM, Sensores 10 Hz"]
    N6 --> N9["Nível 9: Operação Offshore<br/>ROV, OCC Macaé, Navio RSV, Umbilical, HIL"]
    N8 --> N9
    N2 --> N10["Nível 10: Contingência e Segurança<br/>Heartbeat, Watchdog, Anti-Replay SEQ, FSM, Rota 8"]
    N9 --> N10
    N10 --> N11["Nível 11: Painel do Operador<br/>Cockpit HTML, 5 Badges, KPIs, Telemetria, Polling"]
```

---

# NÍVEL 1 — Medidas Básicas (a "régua" de tudo)

### 1.1 Bit e Byte (B)
- 📘 **O que é:** o **bit** é o menor dado possível (`0` ou `1`). Um **byte (B)** é um grupo de **8 bits** (aproximadamente 1 letra, como `W`).
- 🍕 **Analogia:** o bit é um interruptor aceso/apagado; o byte é uma sílaba inteira.
- 🔧 **No nosso projeto:** cada comando do piloto enviado ao ROV ocupa apenas cerca de **80 bytes** (levíssimo!).

### 1.2 Kbps, Mbps e KB/s (velocidade de tráfego)
- 📘 **O que é:** medem quantos dados passam **por segundo** em um fio ou pelo ar.
  - `Mbps` = milhões de bits por segundo.
  - `KB/s` = quilobytes por segundo (`1 KB/s = 8 Kbps`).
- 🍕 **Analogia:** quantos litros de água saem da torneira por segundo.
- 🔧 **No nosso projeto:** os **4 cartões da Coluna 1** do HTML mostram quantos `KB/s` estão passando em tempo real pela **Fibra / Cabo Direto**, pelo **Celular Satélite**, pelo **Túnel VPN WireGuard (`wg0`)** e pelo **Celular Câmera**.

### 1.3 Milissegundo (ms) e Microssegundo (µs)
- 📘 **O que é:** frações muito pequenas de 1 segundo (`1 s = 1.000 ms = 1.000.000 µs`).
- 🍕 **Analogia:** um piscar de olhos demora cerca de `300 ms`.
- 🔧 **No nosso projeto:** medimos o atraso da rede em **ms** (meta ideal `≤ 100 ms`) e o tempo interno do chip ESP32 em **µs** (`Chip: ___ µs` no cabeçalho da telemetria).

---

# NÍVEL 2 — Qualidade de uma Conexão (usa o Nível 1)

### 2.1 Largura de Banda vs. Latência
- 📘 **O que é:**
  - **Largura de banda (Mbps):** quanta carga cabe no caminho por segundo.
  - **Latência (ms):** quanto tempo o dado demora para chegar ao outro lado.
- 🍕 **Analogia:** um caminhão leva milhares de caixas (muita banda), mas viaja devagar (alta latência); uma moto leva um envelope pequeno (pouca banda), mas chega rapidinho (baixa latência).
- 🔧 **No nosso projeto:** na **Rota 4 Assimétrica**, o **vídeo pesado** sobe pelo **Celular Satélite** mientras o **comando do teclado** desce pela **Fibra + WireGuard**!

### 2.2 RTT (*Round-Trip Time* — Tempo de Ida e Volta)
- 📘 **O que é:** o tempo total para o comando sair do Laptop Windows, chegar até o ESP32 no ROV e a confirmação voltar para a tela.
- 🍕 **Analogia:** gritar e cronometrar quanto tempo o eco leva para voltar.
- 🔧 **No nosso projeto:** é o 1º grande cartão do centro do HTML (**Latência Comando RTT**). Na bancada pura fica em `~5 a 15 ms`; com distância marítima simulada fica em `~44 ms` na Fibra e `~110 ms` no Satélite.

### 2.3 Jitter
- 📘 **O que é:** o quanto a latência oscila para cima e para baixo entre um pacote e outro.
- 🔧 **No nosso projeto:** a Fibra/Cabo Direto tem jitter baixíssimo (`±3 ms`), enquanto o Satélite oscila mais (`±10 ms`).

### 2.4 SLA (*Service Level Agreement* — Meta e Teto de Qualidade)
- 📘 **O que é:** o compromisso máximo de atraso aceitável para operar com segurança.
- 🔧 **No nosso projeto:** trabalhamos com dois patamares claros:
  - **Meta ideal da banca (`RTT ≤ 100 ms`):** cumprida com folga na **Rota 1** e na **Rota 4 Assimétrica**;
  - **Teto máximo de segurança (`SLA ≤ 150 ms`):** absorve a operação via **Satélite LEO (Rota 2)**. Passou de `150 ms`, o ROV entra em proteção!

### 2.5 Mediana (P50) e Percentil 95 (P95)
- 📘 **O que é:** formas honestas de resumir dezenas de medições sem deixar um único pico enganar a média:
  - **P50 (Mediana):** o valor típico bem no meio das medições.
  - **P95:** o tempo abaixo do qual ficaram **95% de todos os seus comandos** (pior caso realista).
- 🔧 **No nosso projeto:** aparece no 2º cartão central do HTML (`Mediana (P50) / P95`).

---

# NÍVEL 3 — Conexões Físicas da Nossa Bancada (usa o Nível 1)

### 3.1 Endereço IP
- 📘 **O que é:** o "número de identificação" de cada aparelho dentro de uma rede (ex.: `192.168.50.2` ou `10.88.0.2`).
- 🔧 **No nosso projeto:** o Raspberry Pi 3 opera com **quatro IPs simultâneos**: `192.168.50.2` (Fibra/Cabo `eth0`), `10.88.0.2` (Túnel WireGuard `wg0`), o IP do Hotspot Satélite (`wlan0`) e o IP USB da Câmera (`usb0`)!

### 3.2 Ethernet, Cabo RJ45, `eth0` e Adaptador USB-RJ45
- 📘 **O que é:**
  - **Ethernet / RJ45:** rede física por cabo com conector de clique.
  - **Adaptador USB-RJ45:** peça que cria uma porta de rede RJ45 usando uma entrada USB comum do notebook Windows.
  - **`eth0`:** nome da porta de cabo RJ45 no Raspberry Pi 3.
- 🔧 **No nosso projeto:** ligamos o cabo RJ45 **direto** entre o Adaptador USB-RJ45 do Windows (`192.168.50.1`) e o `eth0` do Raspberry Pi 3 (`192.168.50.2`), representando a **Rota 1 (Fibra Submarina Direta)**.

### 3.3 DHCP *sem Gateway Padrão* (o segredo do Plug-and-Play no Windows)
- 📘 **O que é:**
  - **DHCP:** serviço que entrega um endereço IP automaticamente quando você espeta um cabo.
  - **Gateway Padrão:** indica por qual placa o computador deve procurar a internet geral.
- 🍕 **Analogia:** dar o número do ramal interno do prédio sem mudar o portão principal da rua.
- 🔧 **No nosso projeto:** o script `configurar_cabo_direto_rpi.sh` entrega IP `192.168.50.x` **sem Gateway Padrão**, mantendo o Wi-Fi do Windows 100% livre e simultâneo ao cabo!

### 3.4 Hotspot Wi-Fi e `wlan0` (Celular 1 — Satélite)
- 📘 **O que é:** o Celular 1 cria uma rede Wi-Fi própria conectando sem fio o Laptop Windows e a placa `wlan0` do Raspberry Pi 3.
- 🔧 **No nosso projeto:** o **Celular 1** faz exclusivamente o papel do **Satélite LEO (Rota 2)**.

### 3.5 Tethering USB e `usb0` (Celular 2 — Só Câmera)
- 📘 **O que é:** quando um celular envia dados de rede direto por um **cabo USB** para o computador (`usb0`).
- 🔧 **No nosso projeto:** o **Celular 2** fica ligado por USB no Raspberry Pi 3 fazendo **única e exclusivamente** o envio da imagem da câmera ao vivo!

---

# NÍVEL 4 — Como o Navegador Windows Conversa com o Raspberry Pi

### 4.1 Portas Dedicadas (`:8095` Controle vs. `:8096` Vídeo)
- 📘 **O que é:** números que separam programas diferentes dentro do mesmo IP.
- 🔧 **No nosso projeto:**
  - **Porta `:8095`:** exclusiva para comandos `W/A/S/D/Q/E`, telemetria a `10 Hz` e estado dos LEDs;
  - **Porta `:8096`:** exclusiva para o vídeo ao vivo da câmera (`/video_feed`).

### 4.2 TCP, `HTTP/1.1 Keep-Alive` e `TCP_NODELAY`
- 📘 **O que é:**
  - **TCP:** protocolo confiável que garante entrega sem perder pedaços.
  - **`HTTP/1.1 Keep-Alive`:** mantém a linha aberta entre o Windows e o Raspberry Pi para não abrir conexão nova a cada tecla (`0,26 ms` de custo!).
  - **`TCP_NODELAY`:** manda o pacote de 80 bytes sair na hora, sem esperar acumular mais dados.

### 4.3 CORS e *Private Network Access* (Troca de Rota ao Vivo no Navegador)
- 📘 **O que é:** permissões de segurança (`Access-Control-Allow-Origin` e `Access-Control-Allow-Private-Network`) enviadas pelo servidor.
- 🔧 **No nosso projeto:** permitem que o painel aberto via Túnel WireGuard (`10.88.0.2`) puxe o vídeo pelo IP do Satélite (`wlan0`) e, se o Satélite cair, migre o vídeo instantaneamente de volta para a Fibra (`10.88.0.2` / `192.168.50.2`)!

---

# NÍVEL 5 — Evitando Filas e Engarrafamentos

### 5.1 *Head-of-Line Blocking*, *Bufferbloat* e QoS (`IPTOS_LOWDELAY`)
- 📘 **O que é:** quando fotos pesadas de vídeo entram na frente de um comando minúsculo de teclado e atrasam tudo na fila.
- 🔧 **No nosso projeto:** eliminamos os dois problemas separando o vídeo na porta `:8096` (`~22 FPS`) e marcando a porta `:8095` com prioridade máxima (**QoS `IPTOS_LOWDELAY = 0x10`**).

---

# NÍVEL 6 — Enlaces Offshore, SD-WAN e VPN WireGuard

### 6.1 Fibra Submarina vs. Satélite LEO (Starlink)
- 📘 **O que é:**
  - **Fibra / Cabo Direto:** atraso mínimo (`≤ 100 ms`), ideal para comandos críticos e contingência dedicada.
  - **Satélite LEO (*Low Earth Orbit*):** satélites de órbita baixa em alto-mar com ótima banda para descarregar o vídeo (`≤ 150 ms`).

### 6.2 SD-WAN, Rota 4 Assimétrica e *Hot Failover* (`Auto SD-WAN`)
- 📘 **O que é:**
  - **SD-WAN:** software inteligente que escolhe em tempo real por qual caminho cada dado vai passar.
  - **Rota 4 Assimétrica:** manda o **comando pela Fibra / WireGuard** e traz o **vídeo pelo Celular Satélite** ao mesmo tempo!
  - **Hot Failover (`Auto SD-WAN`):** **se o Satélite cair**, o painel detecta a queda na hora e **muda a operação exclusivamente para a Fibra (`⚡ Failover ➔ Só Fibra`)**, migrando o vídeo sem interromper os comandos nem a telemetria (e mantendo também fallback reverso caso o cabo falhe)!

### 6.3 VPN WireGuard, `ChaCha20-Poly1305`, `MTU 1420` e *Generic Netlink* (`wg0`)
- 📘 **O que é:**
  - **VPN WireGuard:** um "tubo blindado" criptográfico criado direto dentro do *Kernel* do Windows (`10.88.0.1`) e do Linux no Raspberry Pi (`10.88.0.2`, porta UDP `:51820`), impedindo interceptação de imagens ou injeção de comandos falsos no ROV.
  - **ChaCha20-Poly1305, Curve25519 e PSK:** algoritmos modernos que embaralham e autenticam cada pacote adicionando menos de `1 ms` de atraso.
  - **`MTU = 1420 bytes` (`O_WG = 60 B`):** ajuste do tamanho máximo do pacote dentro do túnel descontando os `60 bytes` do envelope criptográfico para evitar fragmentação de quadros de vídeo.
  - **Generic Netlink (`AF_NETLINK`):** canal direto com o Kernel Linux usado pelo nosso controlador `wg_kernel_ctl.py` para levantar `wg0` 100% *offline*, sem depender de downloads externos ou versão de `glibc`.
- 🍕 **Analogia:** em vez de mandar um cartão-postal aberto pela estrada, você coloca a carta dentro de um carro-forte lacrado com chave dupla (`10.88.0.1 ↔ 10.88.0.2`).
- 🔧 **No nosso projeto:** aparece no badge **`🔒 WireGuard Ativo (10.88.0.2)`**, no cartão **`🔐 Túnel VPN WireGuard (wg0)`** na Coluna 1 e na chave ao vivo para comparar o tráfego com e sem VPN durante o Pitch!

---

# NÍVEL 7 — Vídeo Submarino Ao Vivo

### 7.1 FPS, MJPEG, IP Webcam, Larix SRT e *Glass-to-Glass*
- 📘 **O que é:**
  - **IP Webcam (`:8080`) / Larix SRT (`:9000`):** aplicativos no Celular 2 que enviam vídeo ao vivo pelo cabo USB (`usb0`) ao Raspberry Pi.
  - **Glass-to-Glass & Latest-Frame-Only:** o Raspberry Pi descarta fotos velhas e entrega sempre o quadro mais recente, cujo atraso real pode ser medido filmando o **Cronômetro `00:00.000`** na tela.

---

# NÍVEL 8 — Hardware do ROV e Telemetria em Tempo Real

### 8.1 Raspberry Pi 3 vs. ESP32 + 8 LEDs
- 📘 **O que é:**
  - **Raspberry Pi 3:** computador de borda no "navio" gerenciando `eth0`, `wlan0`, `wg0` e `usb0`.
  - **ESP32:** microcontrolador de tempo real (`50 Hz`) ligado por USB Serial (`115200 bps` em `/dev/ttyUSB0`, `latency_timer = 1 ms`) que comanda os **8 LEDs da protoboard** (`W, A, S, D, Q, E, Verde, Vermelho`).

### 8.2 Telemetria Submarina (`10 Hz`) e PWM (`1100–1900 µs`)
- 📘 **O que é:**
  - **Telemetria:** leitura contínua dos sensores e atuadores enviada pelo ROV para a tela do piloto (`10 vezes por segundo`).
  - **PWM (*Pulse-Width Modulation*):** largura do pulso elétrico que controla a potência dos propulsores (`1500 µs` = neutro parado; `> 1500 µs` = avanço; `< 1500 µs` = ré, como `1360 µs` na Rota 8).
- 🔧 **No nosso projeto:** aparece na seção **`📡 Telemetria Submarina em Tempo Real do ROV (ESP32)`** na base da Coluna 2 do HTML, mostrando **Profundidade / Setpoint (`m`)**, **Rumo / Pitch (`°`)**, **Bateria / Corrente / Água (`V · A · °C`)** e **Propulsores PWM (`Esq / Dir / Vert µs`)**.

---

# NÍVEL 9 — Termos do Mundo Offshore (BRS)

- **ROV (*Remotely Operated Vehicle*):** robô submarino operado à distância (ESP32 + 8 LEDs + Celular Câmera).
- **OCC Macaé (*Operations Control Center*):** centro de comando em terra (Laptop Windows).
- **Navio RSV (*ROV Support Vessel*):** embarcação de apoio no mar (Raspberry Pi 3).
- **Cabo Umbilical:** cabo que liga o navio ao robô no fundo do mar (cabo USB entre RPi 3 e ESP32).
- **HIL (*Hardware-in-the-Loop*):** protótipo com hardware físico real operando no circuito.

---

# NÍVEL 10 — Segurança Submarina e Rota 8

### 10.1 Watchdogs Independentes, Rota 8 (`< 5 ms`), Anti-Replay (`SEQ`) e Retomada Humana
- **Watchdog de Vídeo (`650 ms` — Estado 1):** se a câmera congelar, bloqueia o avanço `W` na hora para não colidir às cegas.
- **Rota 8 (`1,50 s` sem sinal — Estado 2):** se todos os enlaces caírem, o ESP32 apaga o LED Verde, pisca o Vermelho e **acende sozinho o LED `S` (Ré) por `4,50 s`** em `< 5 ms` locais.
- **Anti-Replay (`SEQ`) e Retomada Humana (Estado 4):** pacotes atrasados (`SEQ` antigo) são descartados na hora, e após uma falha o ROV exige `3,00 s` de link estável mais clique humano em **`🔓 CONFIRMAR RETOMADA DE CONTROLE`**.

---

# NÍVEL 11 — O Painel do Operador (`cockpit_occ_windows.html`)

- **5 Badges no Topo:** mostram de relance **RPi 3**, **🔒 WireGuard**, **Rota Ativa / Failover**, **ESP32** e **Estado da FSM (0 a 4)**.
- **Coluna 1 (Conexões, VPN e Rotas):** exibe os **4 cartões de rede** (`Cabo/Fibra`, `Celular Satélite`, `Túnel WireGuard wg0` e `Câmera USB`), os **4 botões de rota SD-WAN** (`Auto SD-WAN`: *se o Satélite cair, muda exclusivamente para a Fibra!*) e a chave de criptografia WireGuard.
- **Coluna 2 (Câmera, KPIs e Telemetria):** exibe o vídeo ao vivo, o cronômetro `00:00.000`, os **3 KPIs de rede** (`RTT`, `P50/P95`, `FPS/Mbps`) e os **4 cartões de Telemetria Submarina do ROV** (`Profundidade`, `Rumo/Pitch`, `Energia/Água` e `Propulsores PWM`).
- **Coluna 3 (Pilotagem e Contingência):** faixa explicativa em português simples, botões `W/A/S/D/Q/E`, espelho dos 8 LEDs e botões de simulação para o Pitch.
