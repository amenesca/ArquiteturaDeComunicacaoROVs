# Glossário Didático Procedural — Siglas e Termos do Projeto

**Para quem é leigo em tecnologia.** Este glossário está em **ordem de dependência**: cada termo só usa palavras que já foram explicadas **antes** dele. Se você ler de cima para baixo, nunca vai encontrar uma sigla sem explicação.

**Como cada verbete é organizado:**
- 📘 **O que é** — definição em português simples
- 🍕 **Analogia** — comparação com o dia a dia
- 🔧 **No nosso projeto** — onde isso aparece na sua bancada, no código ou na tela

---

## Mapa de Dependências (qual conceito leva a qual)

```mermaid
flowchart TD
    N1["Nível 1: Medidas<br/>bit, byte, ms, taxa"] --> N2["Nível 2: Qualidade de rede<br/>latência, jitter, perda, RTT, P50, P95"]
    N1 --> N3["Nível 3: Rede básica<br/>IP, interface, RJ45, Wi-Fi, roteador"]
    N3 --> N4["Nível 4: Conversa entre programas<br/>pacote, TCP, porta, HTTP, JSON, API"]
    N2 --> N5["Nível 5: Prioridade e gargalos<br/>QoS, fila, bufferbloat, HOL blocking"]
    N4 --> N5
    N3 --> N6["Nível 6: Enlaces e SD-WAN<br/>4G, satélite LEO, rota, failover, SD-WAN"]
    N5 --> N6
    N1 --> N7["Nível 7: Vídeo<br/>frame, FPS, MJPEG, H.265, SRT, glass-to-glass"]
    N4 --> N7
    N3 --> N8["Nível 8: Hardware<br/>Raspberry Pi, ESP32, GPIO, PWM, serial, reset"]
    N6 --> N9["Nível 9: Mundo offshore<br/>ROV, OCC, FPSO, RSV, umbilical"]
    N8 --> N9
    N2 --> N10["Nível 10: Segurança<br/>heartbeat, watchdog, SEQ, FSM, Rota 8"]
    N5 --> N10
    N8 --> N10
    N9 --> N10
    N10 --> N11["Nível 11: Interface<br/>cockpit, badge, KPI, polling"]
```

---

# NÍVEL 1 — Medidas Básicas (a "régua" de tudo)

### 1.1 Bit
- 📘 **O que é:** a menor unidade de informação de um computador: vale `0` ou `1`.
- 🍕 **Analogia:** um interruptor de luz: apagado (0) ou aceso (1).
- 🔧 **No projeto:** tudo o que viaja nos cabos e no Wi-Fi é uma sequência de bits.

### 1.2 Byte (B)
- 📘 **O que é:** um grupo de **8 bits**. Um caractere de texto, como a letra `W`, ocupa cerca de 1 byte.
- 🍕 **Analogia:** o bit é uma letra e o byte é uma sílaba.
- 🔧 **No projeto:** um comando de teclado tem cerca de **80 bytes**, como `CMD:SEQ=15,BTN=CIMA,S=45.0,...`.

### 1.3 bps, Kbps, Mbps e KB/s (velocidade de transferência)
- 📘 **O que é:** quantos bits (ou bytes) passam **por segundo**.
  - `bps` = bits por segundo. `Kbps` = mil bps. `Mbps` = **um milhão** de bps.
  - `KB/s` = quilobytes por segundo (1 KB/s = 8 Kbps).
- 🍕 **Analogia:** a vazão de uma torneira, em litros por segundo.
- 🔧 **No projeto:**
  - O vídeo da câmera usa cerca de **2 Mbps**.
  - Os cartões `ROTA 1 (wlan0)` e `ROTA 2 (usb0)` do HTML mostram a vazão real em **KB/s**.

### 1.4 Milissegundo (ms) e microssegundo (µs)
- 📘 **O que é:** frações de segundo.
  - 1 ms = **1/1000** de segundo.
  - 1 µs = **1/1.000.000** de segundo.
- 🍕 **Analogia:** um piscar de olhos dura cerca de 300 ms. Em 1 ms, a luz percorre 300 km.
- 🔧 **No projeto:**
  - Os atrasos de rede são medidos em **ms**.
  - O tempo que o ESP32 leva para processar um comando é medido em **µs** (aparece como `Chip: ___ µs`).

---

# NÍVEL 2 — Qualidade de uma Conexão (usa o Nível 1)

### 2.1 Largura de banda / Vazão (throughput)
- 📘 **O que é:** o **máximo** que um enlace consegue transportar por segundo (em Mbps). Ela diz o **tamanho do "cano"**.
- 🍕 **Analogia:** o número de pistas de uma estrada.
- 🔧 **No projeto:** o vídeo precisa de muita banda. O comando precisa de quase nenhuma.

### 2.2 Latência (atraso)
- 📘 **O que é:** o **tempo** que um dado leva para ir de A até B, em ms. Ela diz o **quão rápido** o dado chega, e não o quanto cabe.
- 🍕 **Analogia:** o tempo de viagem de um carro. Uma estrada larga (banda alta) pode ter trânsito lento (latência alta).
- 🔧 **No projeto:** o comando `W` precisa chegar rápido. Por isso a latência importa mais que a banda para o teclado.

> 💡 **Banda e latência são coisas diferentes.** Um satélite pode ter muita banda (vídeo ótimo) e latência alta (comando lento).

### 2.3 RTT (*Round-Trip Time*, "tempo de ida e volta")
- 📘 **O que é:** o tempo **da ida somado ao da volta**: você manda um comando e espera a confirmação voltar.
- 🍕 **Analogia:** gritar num cânion e esperar o eco.
- 🔧 **No projeto:** o KPI `Ida e Volta Cmd` do HTML é um RTT. A meta ideal da banca é **RTT ≤ 100 ms** (Rotas 1 e 4 operam em ~56 ms), com teto operacional de **SLA ≤ 150 ms** para absorver a contingência satelital (Rota 2).

### 2.4 Jitter
- 📘 **O que é:** a **variação** da latência de um pacote para outro.
- 🍕 **Analogia:** um ônibus que ora leva 20 min, ora 5 min, ora 40 min. A média pode ser boa, mas você nunca sabe quando chega.
- 🔧 **No projeto:** a Rota 2 (satélite) tem jitter maior (±10 ms) que a Rota 1 (±4 ms).

### 2.5 Perda de pacotes
- 📘 **O que é:** a porcentagem de dados que **se perdem** no caminho e nunca chegam.
- 🍕 **Analogia:** cartas perdidas pelo correio.
- 🔧 **No projeto:** o 4G offshore degradado perde pacotes. Isso motiva o failover do SD-WAN.

### 2.6 SLA (*Service Level Agreement*)
- 📘 **O que é:** o **limite combinado** de qualidade que o serviço precisa cumprir.
- 🔧 **No projeto:** trabalhamos com dois níveis: **meta ideal ≤ 100 ms** (operação nominal na Rota 1 e Rota 4) e **teto operacional SLA ≤ 150 ms** (contingência satelital LEO na Rota 2). Acima de 150 ms o ROV entra em degradação (Estado 1).

### 2.7 Média, Mediana (P50) e P95
- 📘 **O que é:** formas de resumir muitas medições.
  - **Média:** soma tudo e divide. **Um valor extremo distorce muito a média.**
  - **P50 (mediana):** ordene todos os tempos do menor para o maior. O valor do **meio** é o P50. Ele representa o tempo **típico**.
  - **P95 (percentil 95):** o valor abaixo do qual ficam **95%** das medições. Ele representa o **pior caso realista**.
- 🍕 **Analogia:** em 100 entregas, o P95 é o tempo da 95ª mais rápida. Só 5 entregas demoraram mais.
- 🔧 **No projeto:** o KPI `Mediana (P50) / P95` do HTML usa até 120 comandos. Você usa o P95 para provar que quase todos os comandos cumprem o SLA.

---

# NÍVEL 3 — Rede Básica (usa o Nível 1)

### 3.1 Rede
- 📘 **O que é:** vários dispositivos ligados entre si para trocar dados.
- 🔧 **No projeto:** Desktop, roteador, Raspberry Pi e celular formam uma rede.

### 3.2 Endereço IP
- 📘 **O que é:** o **"endereço de casa"** de um dispositivo na rede, no formato `192.168.18.165`.
- 🍕 **Analogia:** o endereço postal. Sem ele, ninguém sabe para onde enviar.
- 🔧 **No projeto:**
  - Desktop = `192.168.18.130`
  - Raspberry Pi = `192.168.18.165`
  - Roteador = `192.168.18.1`
  - Celular (USB) = `10.192.40.85`

### 3.3 Interface de rede
- 📘 **O que é:** a **"porta de entrada física ou virtual"** por onde um computador se conecta a uma rede. Um computador pode ter várias ao mesmo tempo.
- 🍕 **Analogia:** uma casa com duas portas, uma para a rua da frente e outra para a rua dos fundos.
- 🔧 **No projeto:** o Raspberry Pi tem **duas interfaces simultâneas**. É isso que torna o SD-WAN possível.

### 3.4 Ethernet e RJ45
- 📘 **O que é:**
  - **Ethernet:** a tecnologia de rede **por cabo**.
  - **RJ45:** o **conector** (a pontinha de plástico) do cabo de rede.
- 🔧 **No projeto:** o Desktop (OCC em Macaé) liga no roteador por **cabo RJ45**.

### 3.5 Wi-Fi e `wlan0`
- 📘 **O que é:**
  - **Wi-Fi:** rede **sem fio** por rádio.
  - **`wlan0`:** o **nome** que o Linux dá à placa Wi-Fi.
- 🔧 **No projeto:** `wlan0` é a **Rota 1** (enlace rápido).

### 3.6 Tethering USB, RNDIS e `usb0` / `enx…`
- 📘 **O que é:**
  - **Tethering:** o celular **compartilha sua conexão** com outro aparelho.
  - **Tethering USB:** isso é feito por **cabo USB**.
  - **RNDIS:** o "idioma" que o Android usa para virar uma placa de rede por USB.
  - **`usb0` / `enx…`:** o nome que o Linux dá a essa placa de rede virtual.
- 🔧 **No projeto:** `usb0` é a **Rota 2** (celular → câmera ao vivo). Por ela entra o vídeo.

### 3.7 Roteador, Switch, Gateway
- 📘 **O que é:**
  - **Roteador:** direciona os dados entre redes diferentes (a "central de correios").
  - **Switch:** conecta vários aparelhos na **mesma** rede.
  - **Gateway:** o aparelho que serve de **porta de saída** de uma rede para outra.
- 🔧 **No projeto:** o Raspberry Pi 3 é o **gateway SD-WAN**. Ele é a ponte entre Macaé e o ROV.

### 3.8 LAN e WAN
- 📘 **O que é:**
  - **LAN:** rede **local**, como a da sua casa ou bancada.
  - **WAN:** rede de **longa distância**, que liga lugares distantes (internet, 4G, satélite).
- 🔧 **No projeto:** o enlace entre Macaé e o navio é a **WAN**. Na bancada, o roteador local **simula** essa WAN.

---

# NÍVEL 4 — Como Programas Conversam (usa os Níveis 1 e 3)

### 4.1 Cliente e Servidor
- 📘 **O que é:**
  - **Servidor:** programa que **espera pedidos** e responde.
  - **Cliente:** programa que **faz pedidos**.
- 🍕 **Analogia:** o garçom (servidor) e você (cliente).
- 🔧 **No projeto:**
  - **Servidor:** `rpi_servidor_borda.py`, rodando no Raspberry Pi.
  - **Cliente:** o navegador Firefox no Desktop.

### 4.2 Pacote
- 📘 **O que é:** um **pedaço pequeno** de dado. Tudo na rede é cortado em pacotes, que são remontados no destino.
- 🍕 **Analogia:** mandar um livro por correio, página por página, em envelopes numerados.
- 🔧 **No projeto:** um comando é 1 pacote pequeno. Um quadro de vídeo vira vários pacotes.

### 4.3 Protocolo
- 📘 **O que é:** as **regras de conversa** que dois dispositivos combinam para se entenderem.
- 🍕 **Analogia:** "Alô?", "Pode falar", "Entendi". É a etiqueta da conversa.
- 🔧 **No projeto:** TCP, UDP, HTTP e SRT são protocolos.

### 4.4 Porta de rede (`:8095`, `:8096`, `:8080`, `:9000`)
- 📘 **O que é:** um **número** que diz **qual programa** dentro do computador deve receber o dado. O IP é o prédio e a porta é o apartamento.
- 🍕 **Analogia:** um prédio (IP) com vários apartamentos (portas).
- 🔧 **No projeto:**

| Porta | Quem usa |
| :--- | :--- |
| `:8095` | **Servidor de Controle** (teclado e telemetria) |
| `:8096` | **Servidor de Vídeo** |
| `:8080` | IP Webcam (no celular) |
| `:9000` | Larix / SRT (vídeo) |

### 4.5 TCP e UDP
- 📘 **O que é:**
  - **TCP:** protocolo **confiável**. Confirma cada pacote, reenvia os perdidos e entrega **em ordem**. É mais seguro e um pouco mais lento.
  - **UDP:** protocolo **rápido e sem garantias**. Manda e esquece. Serve para vídeo e jogos.
- 🍕 **Analogia:** TCP é carta registrada com aviso de recebimento. UDP é panfleto jogado na rua.
- 🔧 **No projeto:** os comandos do HTML usam **TCP** (via HTTP). O vídeo SRT do Larix usa **UDP** por baixo.

### 4.6 Handshake (aperto de mão TCP)
- 📘 **O que é:** a "conversa de abertura" de **3 trocas de mensagens** que o TCP faz antes de começar a enviar dados.
- 🍕 **Analogia:** ligar para alguém e esperar "Alô?" antes de falar o recado.
- 🔧 **No projeto:** no Wi-Fi, cada handshake custa **50 a 250 ms**. Refazê-lo a cada tecla era a causa do atraso que você sentiu.

### 4.7 HTTP, GET e POST
- 📘 **O que é:**
  - **HTTP:** protocolo da web, que roda sobre o TCP (4.5).
  - **GET:** "me dê informação".
  - **POST:** "tome estes dados e faça algo".
- 🔧 **No projeto:**
  - `GET /api/state` busca o estado do ROV.
  - `POST /api/action` envia sua tecla.

### 4.8 HTTP/1.0 vs HTTP/1.1 e Keep-Alive
- 📘 **O que é:**
  - **HTTP/1.0:** **fecha a conexão** a cada pedido, então precisa de um handshake novo a cada vez.
  - **HTTP/1.1 + Keep-Alive:** **mantém a conexão aberta** e reaproveita o mesmo "cano" para os próximos pedidos.
- 🍕 **Analogia:** 1.0 é desligar o telefone após cada frase. 1.1 é manter a ligação aberta.
- 🔧 **No projeto:** passar para HTTP/1.1 Keep-Alive baixou o custo para **0,26 ms por comando** no nosso teste.

### 4.9 Algoritmo de Nagle e `TCP_NODELAY`
- 📘 **O que é:**
  - **Nagle:** o sistema **segura** pacotes pequenos por 40 a 200 ms esperando juntar mais dados para economizar rede.
  - **`TCP_NODELAY`:** a configuração que **desliga** essa espera.
- 🍕 **Analogia:** o ônibus que só sai quando enche. `TCP_NODELAY` faz o ônibus sair mesmo com 1 passageiro.
- 🔧 **No projeto:** nosso comando é minúsculo e urgente, então desligamos o Nagle.

### 4.10 JSON
- 📘 **O que é:** um formato de texto para organizar dados, no estilo `{"estado": 0, "depth_m": 18.5}`.
- 🍕 **Analogia:** um formulário preenchido: campo e valor.
- 🔧 **No projeto:** o ESP32 responde em JSON e o servidor envia o estado em JSON para o navegador.

### 4.11 API
- 📘 **O que é:** a **lista de "pedidos" permitidos** que um programa aceita de outros programas.
- 🍕 **Analogia:** o cardápio de um restaurante.
- 🔧 **No projeto:** `/api/state` e `/api/action` são a API do nosso servidor. O HTML só usa o que o cardápio oferece.

### 4.12 Socket
- 📘 **O que é:** o **"encaixe"** de comunicação entre dois programas, formado por IP e porta.
- 🔧 **No projeto:** configuramos o socket com `TCP_NODELAY` e a marcação de prioridade `IPTOS_LOWDELAY`.

---

# NÍVEL 5 — Prioridade e Gargalos (usa os Níveis 2 e 4)

### 5.1 Fila (queue)
- 📘 **O que é:** a **sala de espera** onde os pacotes aguardam a vez de sair pelo enlace.
- 🍕 **Analogia:** a fila do caixa.
- 🔧 **No projeto:** se a fila está cheia de vídeo, o comando espera atrás dele.

### 5.2 Head-of-Line Blocking (bloqueio do primeiro da fila)
- 📘 **O que é:** um item **grande e lento** no começo da fila **atrasa todos os pequenos** atrás dele.
- 🍕 **Analogia:** uma pessoa com carrinho cheio na frente de quem comprou só um chiclete.
- 🔧 **No projeto:** quadros de vídeo grandes seguravam o comando de 80 bytes. Por isso o vídeo vai em outra **porta** (`:8096`).

### 5.3 Bufferbloat
- 📘 **O que é:** **buffers cheios demais** acumulam dados e criam atraso enorme, mesmo com internet "boa".
- 🍕 **Analogia:** uma caixa-d'água enorme antes da torneira: leva muito tempo para esvaziar.
- 🔧 **No projeto:** limitamos o vídeo a **~22 FPS** (pacing) para não encher o buffer do Wi-Fi da Raspberry Pi 3.

### 5.4 QoS (*Quality of Service*, "qualidade de serviço")
- 📘 **O que é:** o conjunto de técnicas para **dar prioridade** a certos dados.
- 🍕 **Analogia:** a fila preferencial de idosos no banco.
- 🔧 **No projeto:** o tráfego de comando recebe prioridade sobre o de vídeo.

### 5.5 `IPTOS_LOWDELAY` (marcador de baixo atraso)
- 📘 **O que é:** uma **etiqueta** no cabeçalho do pacote IP que diz "**este é urgente, mande rápido**".
- 🍕 **Analogia:** o selo "URGENTE" no envelope.
- 🔧 **No projeto:** o socket da porta `:8095` leva essa etiqueta (valor `0x10`).

### 5.6 WMM (*Wi-Fi Multimedia*)
- 📘 **O que é:** o recurso do Wi-Fi que cria **filas diferentes por prioridade** (voz, vídeo, normal) e lê etiquetas como a `IPTOS_LOWDELAY`.
- 🔧 **No projeto:** é ele que **entende** a etiqueta (5.5) e faz o comando passar na frente.

### 5.7 DSCP (e `EF`)
- 📘 **O que é:** o sistema profissional de etiquetas de prioridade. `DSCP 46 EF` significa "**Expedited Forwarding**", a prioridade máxima para voz e comando.
- 🔧 **No projeto:** o desafio original (BRS) especifica `DSCP 46 EF` nos roteadores. Na bancada usamos o equivalente simples `IPTOS_LOWDELAY`.

---

# NÍVEL 6 — Tipos de Enlace e SD-WAN (usa os Níveis 2, 3 e 5)

### 6.1 Enlace (link)
- 📘 **O que é:** **um caminho de comunicação**, como um cabo, um sinal de rádio ou um satélite.
- 🔧 **No projeto:** temos dois enlaces: `wlan0` (Rota 1) e `usb0` (Rota 2).

### 6.2 Fibra óptica, 4G/LTE/5G e Satélite LEO (Starlink)
- 📘 **O que é:**
  - **Fibra:** cabo de vidro com luz. É rápida, estável e tem pouca latência.
  - **4G/LTE/5G:** rede celular. Tem boa latência, mas alcance limitado no mar (~20 km da costa).
  - **LEO (*Low Earth Orbit*):** satélites de **órbita baixa**. Cobrem o mar aberto e têm boa banda, mas latência maior (~110 ms na nossa contingência calibrada).
  - **Starlink:** a rede de satélites LEO da SpaceX.
- 🔧 **No projeto:** na bancada, `wlan0` **representa** Fibra/4G e `usb0` **representa** o satélite LEO.

### 6.3 Rota
- 📘 **O que é:** o **caminho escolhido** para o dado percorrer.
- 🔧 **No projeto:**

| Rota | Caminho |
| :--- | :--- |
| Rota 1 | wlan0 (rápido) |
| Rota 2 | usb0 (satélite) |
| Rota 4 | comando por wlan0 e vídeo por usb0 |
| Rota 8 | **local**, não passa pela WAN |

### 6.4 Roteamento por política (*Policy-Based Routing*)
- 📘 **O que é:** escolher o caminho **conforme o tipo de dado**, e não de forma única para todos.
- 🍕 **Analogia:** caminhão de carga pela rodovia e moto-entregador pela via expressa.
- 🔧 **No projeto:** comando → caminho rápido. Vídeo → caminho largo.

### 6.5 Rota Assimétrica
- 📘 **O que é:** os **dois sentidos usam caminhos diferentes**. Comando desce por um e vídeo sobe por outro.
- 🔧 **No projeto:** é a **Rota 4**, o destaque do seu pitch.

### 6.6 SD-WAN (*Software-Defined WAN*)
- 📘 **O que é:** um **"cérebro em software"** que **monitora vários enlaces** (6.1) e decide automaticamente qual usar para cada tipo de dado (6.4).
- 🍕 **Analogia:** um app de trânsito que escolhe a melhor rua em tempo real.
- 🔧 **No projeto:** o `rpi_servidor_borda.py` é o nosso SD-WAN. Ele observa `wlan0` e `usb0` e aplica as rotas.

### 6.7 Failover e Hot Failover
- 📘 **O que é:**
  - **Failover:** a **troca automática** para o caminho reserva quando o principal falha.
  - **Hot Failover:** a troca é tão rápida que o usuário **nem percebe**.
- 🔧 **No projeto:** o modo `Auto SD-WAN` migra da Rota 4 para a Rota 2 quando o 4G passa de 150 ms.

### 6.8 VPN, WireGuard e IPsec
- 📘 **O que é:**
  - **VPN:** um **túnel criptografado** (embaralhado) para passar dados seguros por uma rede insegura.
  - **WireGuard / IPsec:** dois tipos de VPN.
- 🔧 **No projeto:** aparece no **desafio real** (roteadores MikroTik). **Não** está implementada na bancada.

### 6.9 Overhead
- 📘 **O que é:** o **"peso extra"** de cabeçalhos e controles que acompanham o dado útil.
- 🔧 **No projeto:** o cálculo de banda do desafio soma 10% de overhead e 25% de margem.

---

# NÍVEL 7 — Vídeo (usa os Níveis 1, 2 e 4)

### 7.1 Quadro (frame) e FPS
- 📘 **O que é:**
  - **Frame:** uma **foto** do vídeo.
  - **FPS:** quantos frames **por segundo**. Mais FPS dá um vídeo mais fluido.
- 🔧 **No projeto:** o celular manda cerca de 30 FPS e o servidor entrega cerca de 22 FPS ao navegador.

### 7.2 JPEG e MJPEG
- 📘 **O que é:**
  - **JPEG:** formato de imagem comprimida.
  - **MJPEG (*Motion JPEG*):** vídeo feito como uma **sequência de JPEGs** soltos.
- 🍕 **Analogia:** um flip-book (caderninho de desenhos).
- 🔧 **No projeto:** o IP Webcam e o `/video_feed` usam MJPEG. É simples e de baixa latência, mas gasta mais banda.

### 7.3 Codec, Encoder, H.264 e H.265 (HEVC)
- 📘 **O que é:**
  - **Codec:** o "método de compactar e descompactar" vídeo.
  - **Encoder:** o aparelho ou programa que **compacta**.
  - **H.264 / H.265 (HEVC):** codecs modernos. O H.265 reduz a banda em mais de 40%.
- 🔧 **No projeto:** o desafio real usa um encoder Kiloview S2 (H.265). A bancada usa MJPEG, que é mais simples.

### 7.4 WebRTC
- 📘 **O que é:** tecnologia de **vídeo em tempo real no navegador**, com latência muito baixa.
- 🔧 **No projeto:** aparece no cálculo do desafio real (3 ms de empacotamento). Na bancada **não** é usada.

### 7.5 Stream e `/video_feed`
- 📘 **O que é:**
  - **Stream:** dados que chegam **continuamente**, como uma transmissão ao vivo.
  - **`/video_feed`:** o endereço do servidor de onde o stream sai.
- 🔧 **No projeto:** `http://192.168.18.165:8096/video_feed`.

### 7.6 IP Webcam e Larix Broadcaster
- 📘 **O que é:** apps de celular que transformam a câmera em **fonte de vídeo na rede**.
  - **IP Webcam:** serve MJPEG por HTTP (`:8080`).
  - **Larix Broadcaster:** envia vídeo por **SRT**.
- 🔧 **No projeto:** são as duas formas de a câmera do celular chegar ao Raspberry Pi.

### 7.7 SRT (*Secure Reliable Transport*)
- 📘 **O que é:** protocolo para transmitir vídeo com **baixa latência e recuperação de perdas**. Roda sobre UDP (4.5).
- 🔧 **No projeto:** o Raspberry Pi escuta a porta `:9000`, via ffmpeg, para o Larix.

### 7.8 ffmpeg
- 📘 **O que é:** uma "**faca suíça**" de vídeo, um programa que converte, compacta e recebe vídeo de várias fontes.
- 🔧 **No projeto:** o Pi usa o ffmpeg para ler o SRT e transformá-lo em JPEGs.

### 7.9 Latência *Glass-to-Glass* (vidro a vidro)
- 📘 **O que é:** o atraso desde a **lente da câmera** até a **tela** do operador. É a latência real que o piloto sente.
- 🔧 **No projeto:** o **cronômetro `00:00.000`** do HTML serve para medir isso. Filme o relógio e compare a hora real com a hora na imagem.

### 7.10 Pacing e *Latest-Frame-Only*
- 📘 **O que é:**
  - **Pacing:** **controlar o ritmo** de envio para não sobrecarregar a rede.
  - **Latest-Frame-Only:** entregar sempre o **quadro mais novo** e descartar os atrasados.
- 🍕 **Analogia:** ao ver um jogo ao vivo, melhor pular uns lances do que ver tudo 5 minutos atrasado.
- 🔧 **No projeto:** o vídeo nunca "acumula atraso" no servidor `:8096`.

---

# NÍVEL 8 — Hardware e Sistema (usa os Níveis 1 e 3)

### 8.1 Linux, Ubuntu e Raspberry Pi OS
- 📘 **O que é:** **Linux** é um sistema operacional livre. **Ubuntu** (Desktop) e **Raspberry Pi OS** (Pi) são versões dele.
- 🔧 **No projeto:** os nomes `wlan0`, `usb0` e `/dev/ttyUSB0` vêm do Linux.

### 8.2 Raspberry Pi 3
- 📘 **O que é:** um **mini-computador** do tamanho de um cartão, com Wi-Fi e portas USB.
- 🔧 **No projeto:** é o **gateway SD-WAN** e o **computador de borda** no "navio".

### 8.3 Microcontrolador e ESP32
- 📘 **O que é:**
  - **Microcontrolador:** um **chip pequeno e barato** que roda um único programa e controla peças físicas. Ele não tem sistema operacional.
  - **ESP32:** um microcontrolador popular, com processador rápido e Wi-Fi/Bluetooth.
- 🍕 **Analogia:** o computador é um escritório inteiro. O microcontrolador é um **funcionário especializado em uma tarefa**.
- 🔧 **No projeto:** o ESP32 faz o papel do **cérebro do ROV**.

### 8.4 Firmware e Sketch (`.ino`)
- 📘 **O que é:**
  - **Firmware:** o programa gravado **dentro** do microcontrolador.
  - **Sketch:** o nome do programa no mundo Arduino (arquivo `.ino`).
- 🔧 **No projeto:** `esp32_rov_final.ino`.

### 8.5 Arduino CLI
- 📘 **O que é:** a ferramenta em **linha de comando** para **compilar** (traduzir) e **gravar** o sketch no ESP32.
- 🔧 **No projeto:** o script `01_gravar_esp32_no_desktop.sh` usa o Arduino CLI.

### 8.6 GPIO, LED e Protoboard
- 📘 **O que é:**
  - **GPIO:** os **pinos** do chip que ligam e desligam coisas.
  - **LED:** lâmpada pequena que acende com corrente.
  - **Protoboard:** placa cheia de furinhos para montar circuitos **sem solda**.
- 🔧 **No projeto:** os 8 LEDs ligados nos pinos D22, D18, D19, D21, D5, D4, D2 e D23. Eles **representam os propulsores e os alertas** do ROV.

### 8.7 PWM (*Pulse-Width Modulation*) e a largura de 1500 µs
- 📘 **O que é:** um jeito de **controlar a potência** de um motor enviando pulsos de **largura variável**.
  - 1500 µs = **parado (neutro)**.
  - Valores menores que 1500 = ré. Valores maiores = frente.
  - A faixa vai de 1100 a 1900 µs.
- 🔧 **No projeto:** o ESP32 **calcula** esses valores de forma virtual e mostra no HTML (`PWM Esq / Dir / Vert`).

### 8.8 Serial, UART e baud rate (`115200 bps`)
- 📘 **O que é:**
  - **Serial/UART:** comunicação **bit a bit** por 2 fios, o jeito mais simples de dois chips conversarem.
  - **Baud rate (115200):** a **velocidade combinada** dos dois lados.
  - **USB-Serial:** o USB funcionando como "fio serial", via chip conversor (CP2102).
- 🔧 **No projeto:** o Pi fala com o ESP32 por **USB-Serial a 115200 bps** (~11 KB/s). Um comando de 80 bytes leva **alguns milissegundos** só para atravessar esse fio.

### 8.9 `/dev/ttyUSB0`
- 📘 **O que é:** o **"arquivo-porta"** do Linux que representa o ESP32 conectado por USB.
- 🔧 **No projeto:** o servidor abre `/dev/ttyUSB0` para falar com o ESP32.

### 8.10 DTR, RTS, EN, DOWNLOAD_BOOT e ModemManager (o mistério dos LEDs)
- 📘 **O que é:**
  - **DTR / RTS:** dois fios de **sinalização** do cabo serial. O ESP32 usa os dois para ser **reiniciado** e **entrar em modo de gravação**.
  - **EN:** o pino de **reset** do ESP32.
  - **DOWNLOAD_BOOT:** o modo "esperando receber um programa novo", em que ele **não roda o código do ROV**.
  - **ModemManager:** um serviço do Linux que **testa portas** procurando modems 4G e pode bagunçar o DTR/RTS.
- 🔧 **No projeto:** isso explica por que os LEDs **não acendiam** antes. O ESP32 podia estar preso em DOWNLOAD_BOOT. O botão `🔄 Resetar ESP32` faz um **pulso limpo de reset**.

### 8.11 SSH, SCP e `sudo`
- 📘 **O que é:**
  - **SSH:** controlar **outro computador remotamente** pelo terminal, com segurança.
  - **SCP:** copiar arquivos por SSH.
  - **sudo:** executar um comando com poderes de administrador.
- 🔧 **No projeto:** os scripts `02_` e `03_` usam SSH para enviar arquivos e iniciar o servidor no Pi (`artur@192.168.18.165`).

### 8.12 Thread, Lock e Condição de Corrida (*race condition*)
- 📘 **O que é:**
  - **Thread:** uma "linha de trabalho" paralela dentro de um programa.
  - **Lock (trava):** um cadeado para que **só uma thread por vez** mexa em algo.
  - **Condição de corrida:** bug em que o **resultado depende de quem chegou primeiro**.
- 🍕 **Analogia:** dois cozinheiros pegando o mesmo ovo ao mesmo tempo.
- 🔧 **No projeto:** o heartbeat e o comando disputavam o número `SEQ`. O `_tx_seq_lock` resolveu isso.

---

# NÍVEL 9 — O Mundo Offshore (usa os Níveis 6 e 8)

### 9.1 ROV (*Remotely Operated Vehicle*)
- 📘 **O que é:** um **"robô submarino"** controlado a distância por um cabo.
- 🔧 **No projeto:** o **ESP32 + 8 LEDs** faz o papel do ROV.

### 9.2 Offshore
- 📘 **O que é:** operações **em alto-mar**, longe da costa, como as de petróleo e gás.
- 🔧 **No projeto:** é o ambiente que o desafio da **BRS Robótica Submarina** quer atender.

### 9.3 OCC (*Operations Control Center*) e Macaé
- 📘 **O que é:**
  - **OCC:** o **centro de comando em terra**.
  - **Macaé:** a cidade do RJ onde fica o OCC (polo petrolífero).
- 🔧 **No projeto:** o seu **Desktop** é o OCC.

### 9.4 FPSO e Navio RSV
- 📘 **O que é:**
  - **FPSO:** um navio-plataforma que produz e armazena petróleo.
  - **RSV (*ROV Support Vessel*):** um navio que **carrega e opera o ROV**.
- 🔧 **No projeto:** o **Raspberry Pi** faz o papel do computador de borda do RSV.

### 9.5 Topside e Cabo Umbilical
- 📘 **O que é:**
  - **Topside:** o equipamento **na superfície**, a bordo do navio.
  - **Umbilical:** o cabo que liga o topside ao ROV e leva energia, comando e dados.
- 🔧 **No projeto:** o **cabo USB** entre o Pi e o ESP32 representa o umbilical.

### 9.6 Fathom-X
- 📘 **O que é:** a ponte da Blue Robotics que leva **Ethernet por um cabo simples**, de até 300 m e 80 Mbps.
- 🔧 **No projeto:** aparece no **cálculo do desafio real** (atraso local de 1,5 ms). Na bancada, o USB ocupa esse papel.

### 9.7 POB (*People on Board*) e CAPEX
- 📘 **O que é:**
  - **POB:** pessoas embarcadas no navio. Pilotar de Macaé reduz o POB.
  - **CAPEX:** o **investimento inicial** em equipamentos.
- 🔧 **No projeto:** o CAPEX da Opção 1 é de R$ 12.882 (no README principal).

### 9.8 HIL (*Hardware-in-the-Loop*)
- 📘 **O que é:** testar o sistema com **hardware real no meio**, e não só em simulação de computador.
- 🔧 **No projeto:** a sua bancada **é** um HIL: ESP32, Pi, celular e Desktop reais.

---

# NÍVEL 10 — Segurança e Contingência (usa os Níveis 2, 5, 8 e 9)

### 10.1 Heartbeat ("batimento cardíaco")
- 📘 **O que é:** uma mensagem **pequena e periódica** que diz "**estou vivo**".
- 🍕 **Analogia:** o bip do monitor cardíaco. Se o bip para, algo está errado.
- 🔧 **No projeto:** o Pi manda `HB:SEQ=...` ao ESP32 a cada **200 ms**. O navegador manda `?occ_hb=1` ao Pi a cada **~250 ms**.

### 10.2 Watchdog ("cão de guarda")
- 📘 **O que é:** um vigia que **cronometra** os sinais de vida. Se passar do limite **sem sinal**, ele **dispara uma ação de proteção**.
- 🍕 **Analogia:** o "botão do homem morto" do trem.
- 🔧 **No projeto:** há **três** watchdogs.

| Watchdog | Limite |
| :--- | :--- |
| Vídeo | 650 ms |
| Link do ESP32 | 500 ms (degradação) e 1.500 ms (Rota 8) |
| Link do OCC | 1.600 ms |

### 10.3 `SEQ` (número de sequência) e Anti-Replay
- 📘 **O que é:**
  - **`SEQ`:** um **contador** que só cresce (1, 2, 3…) em cada pacote.
  - **Anti-Replay:** a regra "se chegar um `SEQ` **menor ou igual** ao último aceito, **descarte**".
- 🍕 **Analogia:** a senha numerada do banco. Chamar a senha 5 depois da 10 não faz sentido.
- 🔧 **No projeto:** isso evita que um **comando velho atrasado** na rede mova o ROV. O contador `Descartes` do HTML mostra o `SEQ_DROP`.

### 10.4 Operação atômica
- 📘 **O que é:** uma ação que acontece **inteira ou nada**, sem ninguém interromper no meio.
- 🔧 **No projeto:** o `SEQ` é **atribuído e enviado na mesma operação**. Assim o heartbeat nunca fura a fila.

### 10.5 Máquina de Estados Finitos (FSM) e os 5 Estados
- 📘 **O que é:** um sistema que, a cada instante, está em **exatamente um estado** e muda segundo regras.
- 🍕 **Analogia:** um semáforo: verde, amarelo, vermelho, cada um com sua regra de troca.
- 🔧 **No projeto:**

| Estado | Nome | O que acontece |
| :--- | :--- | :--- |
| 0 | Nominal | Tudo normal. LED Verde aceso. |
| 1 | Degradação | Vídeo caiu ou rede lenta. Avanço (`W`) bloqueado. |
| 2 | Failsafe Rota 8 | Perdeu Macaé. Recuo autônomo. |
| 3 | Autônomo local | Perdeu até o Pi. O ESP32 se cuida sozinho. |
| 4 | Aguarda operador | Link voltou, mas o ROV espera confirmação humana. |

### 10.6 Failsafe e Rota 8
- 📘 **O que é:**
  - **Failsafe:** um modo que, ao falhar, **deixa o sistema seguro**.
  - **Rota 8:** a contingência **local** na borda. Se a WAN cair por **1,50 s**, o ROV recua por 4,50 s e fica parado, **sem depender de Macaé**.
- 🔧 **No projeto:**
  - Os LEDs `Verde` apagam, o `Vermelho` pisca e o `S` acende por 4,50 s.
  - O "< 5 ms" é o tempo do **laço local** calculado no desafio real.

### 10.7 Hovering e Setpoint
- 📘 **O que é:**
  - **Hovering (pairagem):** o ROV **fica parado no lugar**, compensando a correnteza.
  - **Setpoint:** o **valor-alvo** que o sistema tenta manter, como profundidade em metros.
- 🔧 **No projeto:** aparece como `Setpoint: 18.50 m` no HTML.

### 10.8 Human-in-the-Loop (humano no circuito)
- 📘 **O que é:** exigir que uma **pessoa confirme** antes de retomar uma ação perigosa.
- 🔧 **No projeto:** o botão `🔓 CONFIRMAR RETOMADA DE AUTORIDADE`. O ROV não volta sozinho aos comandos depois de um failsafe.

### 10.9 Histerese (e os 3 segundos)
- 📘 **O que é:** exigir que a melhora seja **estável por um tempo** antes de "voltar ao normal". Isso evita ficar alternando a cada oscilação.
- 🍕 **Analogia:** o termostato que não liga e desliga a cada 0,1 °C.
- 🔧 **No projeto:** o link precisa ficar limpo por **3,00 s** antes do Estado 4.

---

# NÍVEL 11 — A Interface (HTML) (usa tudo o que veio antes)

### 11.1 Cockpit, Navegador e HTML
- 📘 **O que é:**
  - **HTML:** a linguagem que descreve uma página web.
  - **Navegador:** o programa que a exibe (Firefox).
  - **Cockpit:** o nome que damos ao **painel do piloto**.
- 🔧 **No projeto:** `cockpit_occ_desktop.html`, servido pelo Raspberry Pi em `http://192.168.18.165:8095`.

### 11.2 Polling e `setTimeout` (atualização periódica)
- 📘 **O que é:** o navegador **pergunta de tempos em tempos** ao servidor "qual o estado agora?" (**polling**), repetindo com `setTimeout`.
- 🔧 **No projeto:** a cada ~250 ms o navegador faz `GET /api/state`. Isso também funciona como o heartbeat do OCC.

### 11.3 Badge
- 📘 **O que é:** uma **etiqueta colorida** de status no topo da tela.
- 🔧 **No projeto:** são 5 badges (RPi3, Rota, Câmera, ESP32, Estado). Verde = ok, amarelo = atenção, vermelho = erro.

### 11.4 KPI (*Key Performance Indicator*)
- 📘 **O que é:** um **indicador-chave de desempenho**, um número que resume como as coisas estão indo.
- 🔧 **No projeto:** os 6 cartões do centro do HTML (RTT, P50/P95, canais, vídeo, saúde do Pi, `SEQ`).

### 11.5 CPU e Temperatura do SoC
- 📘 **O que é:**
  - **CPU:** o "cérebro" do computador. A porcentagem mostra o quanto ele está ocupado.
  - **SoC:** o chip "tudo em um" do Raspberry Pi, que esquenta com o uso.
- 🔧 **No projeto:** o Pi lê isso de `/proc/stat` e `/sys/class/thermal`. Mostra se ele aguenta o vídeo.

### 11.6 Emulação de atraso offshore
- 📘 **O que é:** **inserir atraso artificial** para imitar a rede marítima.
- 🔧 **No projeto:**
  - O checkbox `🌊 Emular atraso offshore` liga e desliga o atraso.
  - **Desligado = velocidade real da bancada** (padrão).
  - **Ligado = mostra a diferença entre as rotas.**
- 💡 O comando `tc netem` do script `configurar_tc_netem_rpi.sh` faz algo parecido, mas **dentro do kernel** do Linux.

---

# 🧠 Resumo em 6 Frases (sua "cola" final)

1. O **vídeo** é pesado e tolera um pouco de atraso. O **comando** é leve e **não tolera atraso**.
2. Por isso o **SD-WAN** usa **dois enlaces** (`wlan0` e `usb0`) e separa os dois tipos de dado: é a **Rota 4 Assimétrica**.
3. Cada tipo de dado tem **seu próprio servidor** (`:8095` e `:8096`). Isso evita o **Head-of-Line Blocking** e o **bufferbloat**.
4. O servidor de comandos é rápido porque usa **HTTP/1.1 Keep-Alive**, **TCP_NODELAY**, **QoS** e **SEQ atômico**.
5. Se algo falha, vigias (**watchdogs**) acionam uma **máquina de estados** de proteção. A pior falha leva à **Rota 8**.
6. Depois de uma falha, o ROV só volta quando o link fica **estável por 3 s** e um **humano confirma**.

> 📎 **Documentos relacionados:**
> - Guia da arquitetura: `ARQUITETURA_CONEXAO_E_ESPECIFICACAO.md`
> - Documentação técnica e pitch: `DOCUMENTACAO_PROJETO_PITCH_ROV.pdf`
