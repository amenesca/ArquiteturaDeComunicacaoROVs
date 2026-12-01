# 🎯 Cola Rápida para a Banca (Q&A do Pitch) — Respostas Simples, Claras e Diretas

**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**  
Pasta: `arquitetura_windows_cabo_celular_rpi_esp32/`

> 💡 **Como usar este guia:** cada pergunta traz primeiro a **"Resposta pronta para falar"** (em linguagem natural, sem enrolação, pensada para responder em 20–30 segundos) e logo abaixo **"Se pedirem detalhe técnico"** caso algum jurado queira aprofundar.

---

## 1. Cálculo de RTT, Latência e Métricas (P50 / P95)

### ❓ 1. "Como vocês calculam o RTT (tempo de ida e volta)? É uma conta teórica ou medição real?"
- 🗣️ **Resposta pronta para falar:**  
  *"Fizemos os dois! No dimensionamento teórico das rotas marítimas, somamos os 4 atrasos clássicos de rede na ida e na volta: processamento nos equipamentos, tempo de fila, tempo de transmissão pelo tamanho do pacote e tempo físico de propagação pela distância. Já aqui na bancada, o RTT na tela é **medido de verdade ponta a ponta**: quando apertamos uma tecla no Windows, um cronômetro dispara na saída do comando, ele atravessa a VPN WireGuard e a rede até o Raspberry Pi, desce pelo cabo serial até o ESP32 acender o LED físico e devolve a confirmação para o navegador — o RTT é a diferença exata entre o relógio de chegada e o de saída."*
- 🔍 **Se pedirem detalhe técnico (a fórmula e a simulação marítima):**
  - **Fórmula teórica usada no projeto:**
    $$D_{\text{total}} = \sum \left(d_{\text{proc}} + d_{\text{fila}} + \frac{L}{R} + \frac{\text{dist}}{v}\right), \qquad \text{RTT} = D_{\text{ida }(\downarrow)} + D_{\text{volta }(\uparrow)}$$
    *(onde $L/R$ é o tamanho do pacote dividido pela banda do link e $\text{dist}/v$ é a distância dividida pela velocidade do sinal na fibra ou no espaço).*
  - **No código real (`cockpit_occ_windows.html` + `rpi_servidor_borda.py`):** usamos `performance.now()` no navegador medindo até o `CMD_ACK` do ESP32. E quando ligamos a chave *"Simular distância marítima"*, o Raspberry Pi desconta o tempo já gasto no cabo USB local e adiciona só a diferença exata para reproduzir os **`~44 ms` da Fibra** ou **`~110 ms` do Satélite LEO**.

---

### ❓ 2. "Por que vocês usam Mediana (P50) e P95 no painel em vez de mostrar apenas a média?"
- 🗣️ **Resposta pronta para falar:**  
  *"Porque em redes sem fio e satélite a média simples engana: um único pico isolado distorce a média para cima, ou esconde oscilações perigosas. A **Mediana (P50)** mostra o comportamento típico do comando no dia a dia, enquanto o **P95** garante para a operação que **95% de todos os comandos** chegaram abaixo daquele tempo — que é o jeito profissional de auditar SLA."*
- 🔍 **Se pedirem detalhe técnico:**
  - Guardamos uma janela deslizante dos últimos **120 comandos reais**.
  - **Meta ideal da banca:** `RTT ≤ 100 ms` (cumprida com folga na Rota 1 Fibra e na Rota 4 Assimétrica: `~10 ms` físico puro na bancada e `~48 ms` com distância offshore simulada).
  - **Teto máximo operacional (SLA):** `RTT ≤ 150 ms` (margem planejada para absorver os `~110 ms` do Satélite LEO em contingência sem travar o ROV).

---

### ❓ 3. "E o atraso do vídeo, como vocês provam na prática quanto tempo a imagem demora?"
- 🗣️ **Resposta pronta para falar:**  
  *"Colocamos um cronômetro de milissegundos (`00:00.000`) na própria tela. Quando apontamos a câmera do celular para esse cronômetro e tiramos um print da tela, aparecem dois horários na mesma foto: o horário real do cronômetro embaixo (por exemplo, `01:15.500`) e o horário que já foi filmado e voltou no vídeo (por exemplo, `01:15.320`). Fazendo `500 − 320`, provamos na hora que o vídeo levou exatamente **`180 ms`** do vidro da câmera até a tela do piloto — e sem acumular atraso, porque o Raspberry Pi descarta quadros velhos e sempre entrega só a foto mais nova."*

---

## 2. SD-WAN, Rota 4 Assimétrica e Failover Automático

### ❓ 4. "Qual é a grande vantagem da Rota 4 Assimétrica? Por que não passar tudo por um caminho só?"
- 🗣️ **Resposta pronta para falar:**  
  *"Porque comando e vídeo têm naturezas opostas: o comando do piloto pesa só **80 bytes**, mas não tolera atraso; já o vídeo pesa **vários megabits por segundo** e entope a fila. Na **Rota 4 Assimétrica**, mandamos os comandos leves pela **Fibra + WireGuard** (chegando rápido, abaixo de `100 ms`, sem fila nenhuma na frente) e subimos o vídeo pesado pelo **Satélite**. Assim usamos o melhor dos dois mundos ao mesmo tempo."*

---

### ❓ 5. "O que acontece se o Satélite cair no meio da operação? E se o cabo romper?"
- 🗣️ **Resposta pronta para falar:**  
  *"Nosso modo **Auto SD-WAN** protege nos dois sentidos sem interromper a missão! Na operação normal (Fibra + Satélite), **se o Satélite cair**, o painel detecta a perda do stream na hora e migra o vídeo automaticamente para operar **100% pela Fibra** (`Failover ➔ Só Fibra`). E no sentido inverso, se o cabo falhar enquanto o Satélite estiver ativo, o sistema detecta em **`420 ms`** — bem antes dos `1,50 s` do failsafe — e joga comandos e telemetria para o Satélite."*

---

## 3. Servidores Separados (`:8095` vs `:8096`) e Compressão de Vídeo

### ❓ 6. "Por que vocês separaram dois servidores no Raspberry Pi (porta `:8095` e porta `:8096`)?"
- 🗣️ **Resposta pronta para falar:**  
  *"Quando testamos tudo na mesma porta no início do projeto, os quadros grandes de vídeo entravam na frente dos pacotes minúsculos de teclado — um problema clássico chamado **Head-of-Line Blocking**. Separando as portas, a **`:8095`** fica exclusiva para comandos e telemetria com conexão sempre aberta (`Keep-Alive`), sem atraso de buffer (`TCP_NODELAY`) e com prioridade máxima de rede (`QoS`), custando só **`0,26 ms`**. Já o vídeo corre isolado na **`:8096`**."*

---

### ❓ 7. "Vocês estão usando H.265 ou WebRTC no vídeo da bancada hoje?"
- 🗣️ **Resposta pronta para falar:**  
  *"Aqui na bancada física usamos **MJPEG** via cabo USB dedicado no segundo celular, entregando sempre apenas o último quadro (**Latest-Frame-Only**) a ~22 FPS. Fizemos essa escolha de propósito para não travar o processador da Raspberry Pi 3 com codificação pesada em software. Já na especificação industrial para o navio real da BRS, essa mesma via de vídeo recebe um encoder dedicado em hardware (**Kiloview S2 em H.265** + empacotamento **WebRTC**), que corta o consumo de banda em mais de **40%** (baixando o cenário crítico de `29,3 Mbps` para `18,2 Mbps`) com apenas `15 a 17 ms` de latência."*

---

## 4. Segurança Cibernética (VPN WireGuard e Anti-Replay)

### ❓ 8. "Como vocês protegem a comunicação contra invasão ou interceptação passando por satélite/rede externa?"
- 🗣️ **Resposta pronta para falar:**  
  *"Criamos um túnel **VPN WireGuard** real direto entre o Kernel do Windows (`10.88.0.1`) e o Kernel do Raspberry Pi (`10.88.0.2`), usando criptografia moderna **ChaCha20-Poly1305**. Ajustamos o tamanho máximo do pacote para **`MTU = 1420 bytes`** (descontando os `60 bytes` do envelope da VPN para não fragmentar quadros de vídeo). No painel conseguimos até ligar e desligar a chave do WireGuard ao vivo para provar que a criptografia adiciona **menos de `1 ms`** de latência!"*
- 🔍 **Detalhe bônus que impressiona jurados técnicos:**
  - No Raspberry Pi, escrevemos um controlador próprio em Python puro (`wg_kernel_ctl.py`) falando direto com o Kernel Linux via *Generic Netlink* (`AF_NETLINK`), funcionando 100% *offline* sem depender de instalar pacotes externos.

---

### ❓ 9. "E se um comando de avançar ficar preso num atraso de satélite e chegar segundos depois fora de hora?"
- 🗣️ **Resposta pronta para falar:**  
  *"Todo pacote leva um número de sequência único que só cresce, o **`SEQ`**. O ESP32 no ROV confere esse número antes de mexer qualquer propulsor: se chegar um pacote atrasado com `SEQ` igual ou menor que o último já executado, o filtro **Anti-Replay** descarta o pacote na hora em menos de `200 microssegundos` (`SEQ_DROP`), impedindo qualquer movimento fantasma."*

---

## 5. Contingência, Vídeo Congelado e Rota 8 (`< 5 ms`)

### ❓ 10. "O que acontece se a internet de comando continuar ótima, mas só a câmera congelar?"
- 🗣️ **Resposta pronta para falar:**  
  *"Tratamos falha de vídeo separada da falha de rede para **proibir pilotagem às cegas**! O Raspberry Pi cronometra cada quadro que chega da câmera USB: se passar mais de **`650 ms`** sem imagem nova, ele avisa o ESP32 na hora, que entra no **Estado 1** e **bloqueia o avanço frontal (`W`)**, protegendo o ROV de bater numa estrutura olhando para uma foto travada."*

---

### ❓ 11. "Como funciona a Rota 8 se cair tudo (Fibra e Satélite juntos)?"
- 🗣️ **Resposta pronta para falar:**  
  *"A **Rota 8** é a contingência autônoma na borda, que independe totalmente de Macaé. Se ficar **`1,50 segundo`** sem sinal da terra, a controladora embarcada corta a autoridade remota em **menos de `5 ms` locais**, entra no **Estado 2**, acende o alerta vermelho e **aciona ré autônoma por `4,50 segundos` (LED `S`)** para afastar o ROV com segurança da estrutura submarina, mantendo profundidade estabilizada."*

---

### ❓ 12. "Por que quando a conexão volta o ROV não volta a obedecer na mesma hora?"
- 🗣️ **Resposta pronta para falar:**  
  *"Por segurança operacional (**Human-in-the-Loop**): no mar, um link que caiu costuma oscilar antes de firmar. Por isso exigimos primeiro **`3,00 segundos` contínuos de link estável** para entrar no **Estado 4**, e mesmo assim o ROV continua travado até o piloto clicar conscientemente em **`CONFIRMAR RETOMADA DE CONTROLE`**, evitando que um comando antigo ou esbarrão dê um tranco inesperado nos propulsores."*

---

## 6. Ponte com o Mundo Real Offshore e Custos (CAPEX)

### ❓ 13. "Como esse protótipo de bancada se traduz nos equipamentos reais do navio da BRS e quanto custa?"
- 🗣️ **Resposta pronta para falar:**  
  *"Nossa bancada é um **Hardware-in-the-Loop** onde cada peça representa exatamente um módulo da arquitetura real: o Windows é o OCC em Macaé; o cabo USB-RJ45 é a Fibra; o Celular 1 é a antena Starlink LEO; o Raspberry Pi 3 faz o papel do roteador SD-WAN marítimo + computador de borda; o Celular 2 representa a câmera com encoder H.265; e o ESP32 com telemetria e 8 LEDs representa a controladora do ROV ligada pelo cabo umbilical `Fathom-X`. Dimensionamos duas opções comerciais reais: uma **Opção 1 enxuta de R\$ 12.882** (com MikroTik, Teltonika, Starlink e encoder Kiloview S2) e uma **Opção 2 de alta resiliência marítima de R\$ 32.863** (com Peplink SpeedFusion e antenas IP68) — um investimento baixo que se paga logo nas primeiras operações ao reduzir pessoal embarcado (POB)."*

---

## ⚡ Tabela Relâmpago de Números (Para Bater o Olho 1 Minuto Antes do Pitch)

| O que a banca pode perguntar | Número exato no nosso projeto |
| :--- | :--- |
| **Meta Ideal de RTT (Banca)** | **`≤ 100 ms`** *(Rota 1 e Rota 4 operam em `~44–48 ms` simulados / `~10 ms` reais)* |
| **Teto Operacional de SLA (Contingência LEO)** | **`≤ 150 ms`** *(absorve Satélite LEO em `~110 ms`)* |
| **Custo por comando na porta `:8095` (`Keep-Alive`)** | **`0,26 ms`** de overhead HTTP |
| **Túnel VPN WireGuard (`wg0`)** | `10.88.0.1 ↔ 10.88.0.2` · Porta UDP `:51820` · **`MTU 1420 B`** (`O_WG = 60 B`) · **`< 1 ms`** |
| **Tempo de *Hot Failover* SD-WAN** | **`< 0,45 s`** (`420 ms` timeout / migração imediata do vídeo p/ Fibra) |
| **Watchdog de Câmera Congelada (Estado 1)** | **`650 ms`** sem quadro novo ➔ bloqueia avanço `W` |
| **Watchdog de Queda Total ➔ Rota 8 (Estado 2)** | **`1,50 s`** sem sinal ➔ resposta local **`< 5 ms`** + **Ré (`LED S`) por `4,50 s`** |
| **Estabilidade p/ Retomada Humana (Estado 4)** | **`3,00 s`** de link limpo + clique em `CONFIRMAR RETOMADA DE CONTROLE` |
| **Malha e Telemetria do ESP32 (`115200 bps`)** | Controle a **`50 Hz`** (`20 ms`) · Telemetria a **`10 Hz`** · *Anti-Replay* `< 200 µs` |
| **CAPEX Real Estimado (4 Zonas Offshore)** | **Opção 1:** R\$ 12.882 · **Opção 2:** R\$ 32.863 |
