# CodigosTestes — Teste Simples e Preparação de Upload para ESP32

Esta pasta contém um código simples de verificação para ESP32 e os utilitários para compilar, gravar (upload) e abrir o monitor serial diretamente deste computador Ubuntu.

---

## 1. Arquivos desta Pasta

| Arquivo | Função |
| :--- | :--- |
| [teste_simples_esp32.ino](teste_simples_esp32/teste_simples_esp32.ino) | Código simples para ESP32: pisca o LED interno (`GPIO 2`) sem bloquear o loop, imprime informações do chip na Serial (`115200 bps`), reage ao botão físico `BOOT` (`GPIO 0`) e aceita comandos via Monitor Serial (`1`/`ON`, `0`/`OFF`, `AUTO`, `PING`, `HELP`). |
| [upload_e_monitor.sh](upload_e_monitor.sh) | Script que compila o código via `arduino-cli`, detecta a porta USB do ESP32 (`/dev/ttyUSB*` ou `/dev/ttyACM*`), faz o upload e abre o Monitor Serial (`--monitor`). |
| [configurar_permissoes_ubuntu.sh](configurar_permissoes_ubuntu.sh) | Script único (com `sudo`) para adicionar seu usuário ao grupo `dialout` e resolver o conflito comum do pacote `brltty` no Ubuntu com adaptadores USB-Serial CH340/CP2102. |

---

## 2. Preparação do Computador (Passos Únicos)

O compilador `arduino-cli` e o pacote oficial da placa **ESP32 (`esp32:esp32`)** já foram instalados no seu usuário (`~/.local/bin/arduino-cli`).

Antes do **primeiro upload físico** pela USB, rode uma única vez no terminal para liberar permissão de escrita na porta serial e evitar que o `brltty` desconecte o ESP32:

```bash
bash CodigosTestes/configurar_permissoes_ubuntu.sh
```

> **Importante:** se o script acabou de adicionar seu usuário ao grupo `dialout`, **encerre a sessão e entre novamente** (ou reinicie o computador) para a permissão passar a valer.

---

## 3. Como Fazer o Upload e Testar

1. **Conecte o ESP32** ao computador usando um **cabo USB de dados** (alguns cabos de celular só carregam energia e não transmitem dados).
2. Execute o upload e abra o Monitor Serial com um único comando:

```bash
bash CodigosTestes/upload_e_monitor.sh --monitor
```

> **Se aparecer `Connecting....._____` e demorar:** segure pressionado o botão **`BOOT`** na placa ESP32 por cerca de 2 segundos até começar a gravar, depois solte.

3. **Como testar no Monitor Serial (115200 bps):**
   - Você verá o LED azul da placa piscar a cada `0,5 s` e mensagens `[HEARTBEAT #N]` a cada `2 s`.
   - Digite `PING` e pressione `Enter` → o ESP32 responde `[PONG]`.
   - Digite `1` (ou `ON`) → acende o LED fixo.
   - Digite `0` (ou `OFF`) → apaga o LED fixo.
   - Digite `AUTO` → volta a piscar automaticamente.
   - Segure o botão físico `BOOT` na placa → o LED acende na hora e o log muda para `botao_BOOT=PRESSIONADO`.

---

## 4. Como Usar Depois para Outros Códigos do Projeto

O mesmo script `upload_e_monitor.sh` serve para gravar os demais firmwares do repositório, passando o caminho da pasta do sketch:

```bash
bash CodigosTestes/upload_e_monitor.sh poc_etapa2_bancada/esp32_rov_bancada_hil --monitor
```
