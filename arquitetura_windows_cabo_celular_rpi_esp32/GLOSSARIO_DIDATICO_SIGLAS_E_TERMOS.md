# Glossário Didático Procedural — Siglas e Termos do Projeto (Arquitetura Windows + Cabo + Satélite + Câmera)

**Para quem é leigo em tecnologia.** Este glossário está organizado em **ordem de dependência**: cada conceito usa apenas ideias já explicadas **antes** dele. Lendo de cima para baixo, nenhuma sigla aparece sem explicação prévia.

**Como cada verbete é organizado:**
- 📘 **O que é** — definição em português simples
- 🍕 **Analogia** — comparação com situações do dia a dia
- 🔧 **No nosso projeto** — onde aparece na bancada (`Windows + USB-RJ45 + 2 Celulares + RPi 3 + ESP32`) ou no painel simplificado (`cockpit_occ_windows.html`)

---

## Mapa de Dependências (qual conceito prepara o próximo)

```mermaid
flowchart TD
    N1["Nível 1: Medidas<br/>bit, byte, ms, Mbps, KB/s"] --> N2["Nível 2: Qualidade da Rede<br/>latência, RTT, jitter, SLA, P50, P95"]
    N1 --> N3["Nível 3: Conexões Físicas<br/>IP, USB-RJ45, eth0, Hotspot Wi-Fi, Tethering USB, DHCP"]
    N3 --> N4["Nível 4: Conversa entre Programas<br/>pacote, TCP, porta, HTTP Keep-Alive, CORS, JSON"]
    N2 --> N5["Nível 5: Prioridade e Filas<br/>Head-of-Line Blocking, bufferbloat, QoS"]
    N4 --> N5
    N3 --> N6["Nível 6: Enlaces Marítimos e SD-WAN<br/>Fibra, Satélite LEO, Rota 4 Assimétrica, Hot Failover"]
    N5 --> N6
    N1 --> N7["Nível 7: Vídeo Submarino<br/>FPS, MJPEG, SRT, Glass-to-Glass, Latest-Frame"]
    N4 --> N7
    N3 --> N8["Nível 8: Hardware da Bancada<br/>Raspberry Pi 3, ESP32, GPIO, 8 LEDs, Serial, DTR/RTS"]
    N6 --> N9["Nível 9: Operação Offshore<br/>ROV, OCC Macaé, Navio RSV, Umbilical, HIL"]
    N8 --> N9
    N2 --> N10["Nível 10: Contingência e Segurança<br/>Heartbeat, Watchdog, Anti-Replay SEQ, FSM, Rota 8"]
    N9 --> N10
    N10 --> N11["Nível 11: Painel Simplificado<br/>Cockpit HTML, Badges, KPIs, Polling"]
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
- 🔧 **No nosso projeto:** os 3 cartões da Coluna 1 do HTML mostram quantos `KB/s` estão passando em tempo real pelo **Cabo Direto**, pelo **Celular Satélite** e pelo **Celular Câmera**.

### 1.3 Milissegundo (ms) e Microssegundo (µs)
- 📘 **O que é:** frações muito pequenas de 1 segundo (`1 s = 1.000 ms = 1.000.000 µs`).
- 🍕 **Analogia:** um piscar de olhos demora cerca de `300 ms`.
- 🔧 **No nosso projeto:** medimos o atraso da rede em **ms** (meta ideal `≤ 100 ms`).

---

# NÍVEL 2 — Qualidade de uma Conexão (usa o Nível 1)

### 2.1 Largura de Banda vs. Latência
- 📘 **O que é:**
  - **Largura de banda (Mbps):** quanta carga cabe no caminho por segundo.
  - **Latência (ms):** quanto tempo o dado demora para chegar ao outro lado.
- 🍕 **Analogia:** um caminhão leva milhares de caixas (muita banda), mas viaja devagar (alta latência); uma moto leva um envelope pequeno (pouca banda), mas chega rapidinho (baixa latência).
- 🔧 **No nosso projeto:** o **vídeo** precisa de banda larga (caminhão = Celular Satélite), enquanto o **comando do teclado** precisa de latência mínima (moto = Cabo Direto)!

### 2.2 RTT (*Round-Trip Time* — Tempo de Ida e Volta)
- 📘 **O que é:** o tempo total para o comando sair do Laptop Windows, chegar até o ESP32 no ROV e a confirmação voltar para a tela.
- 🍕 **Analogia:** gritar e cronometrar quanto tempo o eco leva para voltar.
- 🔧 **No nosso projeto:** é o 1º grande cartão do centro do HTML (**Latência Comando RTT**). Na bancada pura fica em `~5 a 15 ms`; com distância marítima simulada fica em `~44 ms` no Cabo e `~110 ms` no Satélite.

### 2.3 Jitter
- 📘 **O que é:** o quanto a latência oscila para cima e para baixo entre um pacote e outro.
- 🔧 **No nosso projeto:** o Cabo Direto tem jitter baixíssimo (`±3 ms`), enquanto o Satélite oscila mais (`±10 ms`).

### 2.4 SLA (*Service Level Agreement* — Meta e Teto de Qualidade)
- 📘 **O que é:** o compromisso máximo de atraso aceitável para operar com segurança.
- 🔧 **No nosso projeto:** trabalhamos com dois patamares claros:
  - **Meta ideal da banca (`RTT ≤ 100 ms`):** cumprida com folga na **Rota 1** e na **Rota 4 Assimétrica**;
  - **Teto máximo de segurança (`SLA ≤ 150 ms`):** permite continuar operando pelo **Satélite LEO (Rota 2)** quando o cabo cai. Passou de `150 ms`, o ROV entra em proteção!

### 2.5 Mediana (P50) e Percentil 95 (P95)
- 📘 **O que é:** formas honestas de resumir dezenas de medições sem deixar um único pico enganar a média:
  - **P50 (Mediana):** o valor típico bem no meio das medições.
  - **P95:** o tempo abaixo do qual ficaram **95% de todos os seus comandos** (pior caso realista).
- 🔧 **No nosso projeto:** aparece no 2º cartão central do HTML (`Mediana (P50) / P95`).

---

# NÍVEL 3 — Conexões Físicas da Nossa Bancada (usa o Nível 1)

### 3.1 Endereço IP
- 📘 **O que é:** o "número de identificação" de cada aparelho dentro de uma rede (ex.: `192.168.50.2`).
- 🔧 **No nosso projeto:** o Raspberry Pi 3 tem **três IPs diferentes ao mesmo tempo** — um para o Cabo, um para o Satélite e um para a Câmera!

### 3.2 Ethernet, Cabo RJ45, `eth0` e Adaptador USB-RJ45
- 📘 **O que é:**
  - **Ethernet / RJ45:** rede física por cabo com conector de clique.
  - **Adaptador USB-RJ45:** peça que cria uma porta de rede RJ45 usando uma entrada USB comum do notebook Windows.
  - **`eth0`:** nome da porta de cabo RJ45 no Raspberry Pi 3.
- 🔧 **No nosso projeto:** ligamos o cabo RJ45 **direto** entre o Adaptador USB-RJ45 do Windows e o `eth0` do Raspberry Pi 3 (`192.168.50.2`). Isso forma a **Rota 1 (Cabo Direto)**.

### 3.3 DHCP *sem Gateway Padrão* (o segredo do Plug-and-Play no Windows)
- 📘 **O que é:**
  - **DHCP:** serviço que entrega um endereço IP automaticamente quando você espeta um cabo.
  - **Gateway Padrão:** indica por qual placa o computador deve procurar a internet geral.
- 🍕 **Analogia:** dar o número do ramal interno do prédio sem mudar o portão principal da rua.
- 🔧 **No nosso projeto:** o script `configurar_cabo_direto_rpi.sh` faz o Raspberry Pi entregar um IP `192.168.50.x` automático para o seu Adaptador USB-RJ45 (funcionando mesmo sem senha de Administrador!), mas **sem Gateway Padrão**, para nunca atrapalhar o Wi-Fi do Windows!

### 3.4 Hotspot Wi-Fi e `wlan0` (Celular 1 — Satélite)
- 📘 **O que é:**
  - **Hotspot Wi-Fi (Roteador Wi-Fi do celular):** o Celular 1 cria uma rede Wi-Fi própria para conectar o Laptop Windows e o Raspberry Pi 3 sem fio.
  - **`wlan0`:** nome da placa Wi-Fi interna do Raspberry Pi 3.
- 🔧 **No nosso projeto:** o **Celular 1** faz exclusivamente o papel do **Satélite LEO (Rota 2)**.

### 3.5 Tethering USB e `usb0` (Celular 2 — Só Câmera)
- 📘 **O que é:** quando um celular envia dados de rede direto por um **cabo USB** para o computador (`usb0`).
- 🔧 **No nosso projeto:** o **Celular 2** fica ligado por USB no Raspberry Pi 3 fazendo **única e exclusivamente** o envio da imagem da câmera ao vivo!

---

# NÍVEL 4 — Como o Navegador Windows Conversa com o Raspberry Pi

### 4.1 Portas Dedicadas (`:8095` Controle vs. `:8096` Vídeo)
- 📘 **O que é:** números que separam programas diferentes dentro do mesmo IP.
- 🔧 **No nosso projeto:**
  - **Porta `:8095`:** exclusiva para comandos `W/A/S/D/Q/E` e estado dos LEDs;
  - **Porta `:8096`:** exclusiva para o vídeo ao vivo da câmera (`/video_feed`).

### 4.2 TCP, `HTTP/1.1 Keep-Alive` e `TCP_NODELAY`
- 📘 **O que é:**
  - **TCP:** protocolo confiável que garante entrega sem perder pedaços.
  - **`HTTP/1.1 Keep-Alive`:** mantém a linha aberta entre o Windows e o Raspberry Pi para não perder tempo abrindo conexão nova a cada tecla (`0,26 ms` de custo!).
  - **`TCP_NODELAY`:** manda o pacote de 80 bytes sair na hora, sem esperar acumular mais dados.

### 4.3 CORS e *Private Network Access* (Troca de IP ao Vivo no Navegador)
- 📘 **O que é:** permissões de segurança (`Access-Control-Allow-Origin` e `Access-Control-Allow-Private-Network`) enviadas pelo servidor.
- 🔧 **No nosso projeto:** permitem que a página aberta pelo IP do Cabo (`192.168.50.2`) mude instantaneamente suas mensagens para o IP do Celular Satélite (`192.168.43.x`) quando você puxa o cabo RJ45 da mão!

---

# NÍVEL 5 — Evitando Filas e Engarrafamentos

### 5.1 *Head-of-Line Blocking* e *Bufferbloat*
- 📘 **O que é:** quando fotos pesadas de vídeo entram na frente de um comando minúsculo de teclado e atrasam tudo na fila.
- 🔧 **No nosso projeto:** eliminamos os dois problemas separando o vídeo na porta `:8096` (limitado a `~22 FPS`) e marcando a porta `:8095` com etiqueta de urgência máxima (**QoS `IPTOS_LOWDELAY`**).

---

# NÍVEL 6 — Enlaces Offshore e SD-WAN

### 6.1 Fibra Submarina vs. Satélite LEO (Starlink)
- 📘 **O que é:**
  - **Fibra / Cabo Direto:** atraso mínimo (`≤ 100 ms`), ideal para comandos.
  - **Satélite LEO (*Low Earth Orbit*):** satélites de órbita baixa em alto-mar; têm ótima banda para vídeo, mas atraso um pouco maior (`~110 ms`, dentro do teto `≤ 150 ms`).

### 6.2 SD-WAN, Rota 4 Assimétrica e *Hot Failover*
- 📘 **O que é:**
  - **SD-WAN:** software inteligente que escolhe em tempo real por qual caminho cada dado vai passar.
  - **Rota 4 Assimétrica:** manda o **comando pelo Cabo Direto / WireGuard** e traz o **vídeo pelo Celular Satélite** ao mesmo tempo!
  - **Hot Failover (`Auto SD-WAN`):** se você puxar o cabo RJ45, o painel detecta em `< 0,45 s` e desvia os comandos automaticamente para o Celular Satélite sem parar o ROV!

### 6.3 VPN WireGuard, `ChaCha20-Poly1305`, `MTU 1420` e *Generic Netlink* (`wg0`)
- 📘 **O que é:**
  - **VPN WireGuard:** um "tubo blindado" criptográfico criado direto dentro do núcleo (*Kernel*) do Windows (`10.88.0.1`) e do Linux no Raspberry Pi (`10.88.0.2`, porta UDP `:51820`), impedindo que qualquer pessoa intercepte imagens ou injete comandos falsos no ROV.
  - **ChaCha20-Poly1305 & Curve25519:** algoritmos matemáticos ultrarrápidos que embaralham e autenticam cada pacote adicionando menos de `1 ms` de atraso.
  - **`MTU = 1420 bytes` ($O_{\text{WG}} = 60\text{ B}$):** ajuste do tamanho máximo do pacote dentro do túnel para descontar os `60 bytes` do envelope criptográfico, evitando que quadros de vídeo precisem ser picotados em dois.
  - **Generic Netlink (`AF_NETLINK`):** canal direto de comunicação com o Kernel Linux usado pelo nosso script `wg_kernel_ctl.py` para levantar o túnel `wg0` 100% *offline*, sem depender de downloads externos.
- 🍕 **Analogia:** em vez de mandar um cartão-postal aberto pela estrada, você coloca a carta dentro de um carro-forte lacrado com chave dupla (`10.88.0.1 ↔ 10.88.0.2`).
- 🔧 **No nosso projeto:** aparece no badge **`🔒 WireGuard Ativo (10.88.0.2)`** no topo, no cartão **`🔐 Túnel VPN WireGuard (wg0)`** na Coluna 1 (mostrando `KB/s` criptografados) e na chave ao vivo para ligar/desligar a criptografia durante o Pitch!

---

# NÍVEL 7 — Vídeo Submarino Ao Vivo

### 7.1 FPS, MJPEG, IP Webcam e Larix SRT
- 📘 **O que é:**
  - **FPS:** quadros de imagem por segundo.
  - **IP Webcam (`:8080`):** aplicativo que envia quadros **MJPEG** simples pelo cabo USB do Celular 2.
  - **Larix Broadcaster (`:9000`):** aplicativo profissional que transmite vídeo pelo protocolo **SRT** de baixa latência.

### 7.2 Latência *Glass-to-Glass* e *Latest-Frame-Only*
- 📘 **O que é:**
  - **Glass-to-Glass:** atraso real entre o mundo real na frente da câmera e o monitor do piloto (medido apontando o Celular 2 para o **Cronômetro `00:00.000`** na tela!).
  - **Latest-Frame-Only:** o Raspberry Pi descarta fotos velhas e entrega sempre o quadro mais recente.

---

# NÍVEL 8 — Hardware do ROV na Bancada

### 8.1 Raspberry Pi 3 vs. ESP32 + 8 LEDs
- 📘 **O que é:**
  - **Raspberry Pi 3:** minicomputador Linux que fica no "navio" gerenciando as 3 redes (`eth0`, `wlan0`, `usb0`).
  - **ESP32:** microcontrolador de tempo real (`50 Hz`) ligado por USB Serial (`115200 bps` em `/dev/ttyUSB0`) que comanda os **8 LEDs da protoboard** representando os propulsores (`W, A, S, D, Q, E`) e luzes de status (`Verde` e `Vermelho`).
- 🔧 **No nosso projeto:** o botão `🔄 Resetar ESP32` envia um pulso limpo (`DTR/RTS`) caso o Linux prenda a placa ao ligar.

---

# NÍVEL 9 — Termos do Mundo Offshore (BRS)

- **ROV (*Remotely Operated Vehicle*):** robô submarino operado à distância (representado pelo ESP32 + 8 LEDs + Celular Câmera).
- **OCC Macaé (*Operations Control Center*):** sala de comando em terra firme (representada pelo seu Laptop Windows).
- **Navio RSV (*ROV Support Vessel*):** embarcação de apoio no mar (representada pelo Raspberry Pi 3).
- **Cabo Umbilical:** cabo que desce do navio até o robô no fundo do mar (cabo USB entre RPi 3 e ESP32).
- **HIL (*Hardware-in-the-Loop*):** protótipo com peças físicas reais conversando de verdade (exatamente a sua bancada!).

---

# NÍVEL 10 — Segurança Submarina e Rota 8

### 10.1 Heartbeat e Watchdogs Independentes
- 📘 **O que é:** sinais periódicos de "estou vivo" vigiados por cronômetros automáticos (**watchdogs**):
  - **Watchdog da Câmera (`650 ms`):** se o vídeo congelar, bloqueia o avanço `W` na hora para o piloto não bater às cegas (**Estado 1**).
  - **Watchdog de Queda Total (`1,50 s`):** se o Cabo RJ45 **e** o Celular Satélite caírem juntos, aciona a **Rota 8**!

### 10.2 Rota 8 (`< 5 ms` na Borda — Estado 2)
- 📘 **O que é:** manobra autônoma local sem depender de Macaé: o ESP32 apaga o LED Verde, pisca o Vermelho e **acende sozinho o LED `S` (Ré) por `4,50 s`** para afastar o ROV da estrutura submarina e estacionar em segurança.

### 10.3 Anti-Replay (`SEQ`) e Retomada Humana (Estado 4)
- 📘 **O que é:**
  - **Anti-Replay (`SEQ`):** todo comando leva uma senha crescente (`1, 2, 3...`). Pacotes velhos atrasados são descartados na hora pelo ESP32.
  - **Retomada Humana (Estado 4):** quando a conexão volta e fica estável por `3,00 s`, o ROV aguarda você clicar em **`🔓 CONFIRMAR RETOMADA DE CONTROLE`** antes de voltar a se mexer.

---

# NÍVEL 11 — O Painel Simplificado (`cockpit_occ_windows.html`)

- **4 Badges no Topo:** mostram de relance se o **RPi 3**, a **Rota**, o **ESP32** e o **Estado de Segurança (0 a 4)** estão normais.
- **Coluna 1 (Conexões e Rotas):** mostra os 3 aparelhos conectados e os 4 botões de rota SD-WAN.
- **Coluna 2 (Câmera e 3 KPIs):** vídeo ao vivo, cronômetro `00:00.000` e os 3 números-chave (**RTT**, **P50/P95** e **FPS/Mbps**).
- **Coluna 3 (Pilotagem e Contingência):** faixa explicativa em português simples, botões `W/A/S/D/Q/E`, espelho dos 8 LEDs e botões rápidos para demonstrar falhas no Pitch.
