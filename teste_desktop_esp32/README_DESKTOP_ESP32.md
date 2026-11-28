# Teste Direto no Desktop Ubuntu (Somente PC + ESP32 via USB)

Esta pasta reúne todos os arquivos independentes para você plugar o **ESP32 direto neste computador Ubuntu**, gravar o código Arduino e testar pela interface HTML no navegador (sem notebook e sem Raspberry Pi).

---

## 1. Arquivos desta Pasta

| Arquivo | Função |
| :--- | :--- |
| [esp32_rov_desktop.ino](esp32_rov_desktop/esp32_rov_desktop.ino) | Código Arduino para o ESP32: simula os motores (`pwm_esq`, `pwm_dir`, `pwm_vert`), gera leituras fictícias de sensores (`profundidade`, `rumo`, `pitch`, `temperatura`, `corrente`, `bateria`), executa o Failsafe em `1,50 s` no LED azul (`GPIO 2`) e responde imediatamente com `seq_echo` + JSON. |
| [01_configurar_usb_ubuntu.sh](01_configurar_usb_ubuntu.sh) | Script único (`sudo`) para liberar o grupo `dialout` e remover conflito com `brltty` no Ubuntu. |
| [02_upload_esp32.sh](02_upload_esp32.sh) | Compila e faz o upload direto para o ESP32 via `arduino-cli`. |
| [03_iniciar_teste_desktop.sh](03_iniciar_teste_desktop.sh) | Inicia a ponte USB/HTTP local (`porta 8090`) e abre a interface HTML no seu navegador. |
| [ponte_usb_desktop.py](ponte_usb_desktop.py) | Ponte Python USB (`pyserial` ↔ HTTP) que conversa com o ESP32 e envia os logs JSON ao vivo para a interface. |
| [interface_teste_esp32.html](interface_teste_esp32.html) | Interface no navegador com botões direcionais (`W/A/S/D` ou setas), medidor real de **Ida e Volta Desktop ↔ ESP32**, sensores fictícios e console JSON ao vivo. |

---

## 2. Como Rodar em 3 Passos no Seu Desktop

### Passo 1 — Permissão USB no Ubuntu (somente na primeira vez)
```bash
bash teste_desktop_esp32/01_configurar_usb_ubuntu.sh
```
*(Se o script adicionou você ao grupo `dialout`, encerre a sessão e entre novamente no Ubuntu.)*

### Passo 2 — Plugar o ESP32 no Cabo USB de Dados e Gravar o Código
```bash
bash teste_desktop_esp32/02_upload_esp32.sh
```
*(Se quiser ver no Monitor Serial do terminal logo após gravar, adicione `--monitor` no final.)*

### Passo 3 — Abrir a Interface de Teste no Navegador
```bash
bash teste_desktop_esp32/03_iniciar_teste_desktop.sh
```
O terminal iniciará a ponte em `http://localhost:8090` e abrirá o navegador automaticamente.

Agora basta apertar **⬆️ Cima (`W`)**, **⬇️ Baixo (`S`)**, **⬅️ Esq (`A`)**, **➡️ Dir (`D`)** ou clicar em **⚠️ Cortar Sinal** para observar:
- O **LED azul da placa ESP32 (`GPIO 2`)** acender/piscar fisicamente na hora;
- O **tempo real de Ida e Volta** Desktop ↔ USB ↔ ESP32 ↔ Desktop em milissegundos;
- As linhas JSON reais cuspidas pelo ESP32 na coluna da direita!
