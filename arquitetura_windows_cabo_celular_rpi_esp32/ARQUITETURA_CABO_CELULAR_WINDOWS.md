# Arquitetura Oficial: Laptop Windows + Adaptador USB-RJ45 (Cabo Direto) + Celular Satélite + Celular Câmera + RPi 3 + ESP32

**HackIES 2026 · Desafio 1 (D01) — BRS Robótica Submarina**  
Pasta do Projeto: `arquitetura_windows_cabo_celular_rpi_esp32/`

Esta é a arquitetura **definitiva, portátil e limpa** do projeto, feita sob medida para funcionar em qualquer bancada ou auditório de Pitch usando o **Adaptador USB-RJ45** ligado direto no Raspberry Pi 3, **1 celular simulando o Satélite LEO** e **1 celular dedicado exclusivamente à Câmera do ROV**.

---

## 1. Papel de Cada Equipamento (Zero Confusão!)

| Equipamento na Bancada | Onde Conecta | Papel no Mundo Real Offshore (BRS) |
| :--- | :--- | :--- |
| **Laptop Windows + Adaptador USB-RJ45** | USB-RJ45 (Cabo) + Wi-Fi (Celular 1) | **OCC Macaé (Terra):** console do piloto com o painel `cockpit_occ_windows.html` simplificado e didático. |
| **Cabo de Rede RJ45 Direto** | Adaptador USB-RJ45 ↔ Porta `eth0` do RPi 3 | **ROTA 1 — Cabo / Fibra Submarina Direta:** caminho ultrarrápido para comandos (`Meta ≤ 100 ms`). |
| **Celular 1 (Só Hotspot Wi-Fi)** | Conecta o Wi-Fi do Windows e o `wlan0` do RPi 3 | **ROTA 2 — Satélite LEO (Starlink):** caminho sem fio independente para o vídeo pesado e **Failover Automático** se o cabo for puxado (`Teto SLA ≤ 150 ms`). |
| **Celular 2 (Só Cabo USB no RPi 3)** | Cabo USB ↔ Porta USB do RPi 3 (`usb0`) | **Câmera Submarina do ROV:** roda apenas **IP Webcam** (`:8080`) ou **Larix SRT** (`:9000`). *Não roteia internet para ninguém!* |
| **Raspberry Pi 3** | Recebe Cabo (`eth0`), Wi-Fi (`wlan0`), Câmera (`usb0`) e ESP32 | **Navio RSV / Computador de Borda SD-WAN:** separa o Servidor de Controle (`:8095`) do Servidor de Vídeo (`:8096`) e vigia a **Rota 8**. |
| **ESP32 + 8 LEDs** | Cabo USB Serial no RPi 3 (`/dev/ttyUSB0`) | **ROV no Fundo do Mar:** acende os 8 LEDs (`W, A, S, D, Q, E, Verde, Vermelho`), filtra pacotes atrasados (`SEQ`) e executa a **Rota 8 (`< 5 ms`)**. |

---

## 2. Diagrama Físico da Bancada

```mermaid
flowchart LR
    subgraph OCC["TERRA: OCC Macaé — Laptop Windows"]
        UI["Navegador Windows\ncockpit_occ_windows.html\n(Simplificado em 3 Colunas)"]
        ADAP["🔌 Adaptador USB-RJ45"]
        WWIN["📶 Placa Wi-Fi do Windows"]
        UI --- ADAP
        UI --- WWIN
    end

    subgraph ENLACES["2 CAMINHOS FÍSICOS INDEPENDENTES (SD-WAN)"]
        CABO["🔌 ROTA 1: Cabo RJ45 Direto\nRede 192.168.50.x (Sem Roteador!)\nMeta Ideal: <= 100 ms"]
        SAT["🛰️ ROTA 2: Celular 1 (Hotspot Wi-Fi)\nSimula Satélite LEO / Starlink\nTeto SLA: <= 150 ms"]
    end

    subgraph RPI["MAR: Navio RSV — Raspberry Pi 3"]
        ETH["eth0 (192.168.50.2)"]
        WLAN["wlan0 (IP do Hotspot)"]
        SRV["rpi_servidor_borda.py\n• :8095 Servidor Controle (Keep-Alive + QoS)\n• :8096 Servidor Vídeo (~22 FPS Isolado)"]
        ETH --- SRV
        WLAN --- SRV
    end

    subgraph ROV["FUNDO DO MAR: ROV Submerso"]
        CAM["📷 Celular 2 — SÓ CÂMERA\nUSB Tethering (usb0)\nIP Webcam / Larix SRT"]
        ESP["💡 ESP32 + 8 LEDs (/dev/ttyUSB0)\nW=D22 A=D18 S=D19 D=D21\nQ=D5 E=D4 Verde=D2 Vermelho=D23"]
    end

    ADAP <-->|"Comandos Rápidos (:8095)"| CABO <--> ETH
    WWIN <-->|"Vídeo (:8096) + Failover (:8095)"| SAT <--> WLAN
    CAM -->|"Cabo USB exclusivo"| SRV
    SRV <-->|"Serial 115200 bps\nRota 8 (< 5 ms)"| ESP
```

---

## 3. Como Funciona Cada Botão de Rota no Novo HTML Simplificado

| Botão no Painel | Por onde vai o Comando (`:8095`) | Por onde vem o Vídeo (`:8096`) | O que mostrar para a Banca |
| :--- | :--- | :--- | :--- |
| **🔌 Rota 1 — Só Cabo Direto** | Cabo RJ45 (`eth0`) | Cabo RJ45 (`eth0`) | Menor latência (`~44 ms` emulado `≤ 100 ms`), tudo passando pelo fio. |
| **🛰️ Rota 2 — Só Satélite** | Celular Satélite (`wlan0`) | Celular Satélite (`wlan0`) | Tudo sem fio pelo satélite (`~110 ms` emulado `≤ 150 ms`). |
| **⭐ Rota 4 — Assimétrica (Ideal)** | **Cabo RJ45 (`eth0`)** | **Celular Satélite (`wlan0`)** | **Destaque do projeto:** comando voa pelo cabo sem fila enquanto o vídeo pesado sobe pelo satélite! |
| **🔄 Auto SD-WAN (Failover)** | Cabo RJ45 ➔ **Puxou o cabo? Vai p/ Satélite!** | Celular Satélite (`wlan0`) | **Teste ao vivo:** puxe o cabo RJ45 do adaptador USB e continue pilotando os LEDs sem parar! |

---

## 4. Passo a Passo Amanhã (Assim que Retirar o Adaptador USB-RJ45)

### Passo 1 — Ligar os Equipamentos (2 minutos)
1. **Celular 1 (Satélite):** ligue o **Roteador Wi-Fi (Hotspot)** dele e conecte nele tanto o **Wi-Fi do Laptop Windows** quanto o **Wi-Fi do Raspberry Pi 3**. *(Observação: nem precisa ter pacote de dados 4G ativo se não quiser — só o Wi-Fi local do Hotspot já cria a rede sem fio entre o Windows e o RPi 3!)*
2. **Adaptador USB-RJ45 + Cabo de Rede:** plugue o adaptador na USB do **Laptop Windows** e ligue o cabo RJ45 direto na porta **`eth0` do Raspberry Pi 3**.
3. **Celular 2 (Câmera):** plugue por cabo USB no **Raspberry Pi 3**, ative **Tethering USB** nas configurações do Android e abra o app **IP Webcam** (*Iniciar servidor*).
4. **ESP32 (8 LEDs):** plugue na outra porta USB do **Raspberry Pi 3**.

### Passo 2 — Configurar e Enviar pelo Windows (1 vez só!)
Abra o **PowerShell** na pasta `arquitetura_windows_cabo_celular_rpi_esp32/`:

1. **Enviar tudo para o Raspberry Pi 3 e ativar o Cabo Direto (`192.168.50.2`):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\02_enviar_para_raspberry.ps1
   ```
   - Na 1ª vez, se o cabo ainda não tiver IP, informe o IP do Raspberry Pi no Hotspot do Celular 1 (ou `raspberrypi.local`).
   - Esse comando já copia os arquivos **e configura automaticamente `192.168.50.2/24` + DHCP sem gateway no `eth0` do Raspberry Pi 3!**
   - Assim, o seu Adaptador USB-RJ45 no Windows recebe IP `192.168.50.x` **sozinho (Plug-and-Play, até sem Admin!)** sem atrapalhar o Wi-Fi do Windows.
   - *(Opcional: se preferir fixar manualmente `192.168.50.1` no Windows como Administrador, rode `powershell -ExecutionPolicy Bypass -File .\01_configurar_cabo_direto_windows.ps1`).*

### Passo 3 — Abrir o Painel para Operar e Apresentar
Basta dar **dois cliques** no arquivo **`INICIAR_PAINEL_WINDOWS.bat`** (ou rodar no PowerShell):
```powershell
powershell -ExecutionPolicy Bypass -File .\03_iniciar_remoto_e_abrir_cockpit.ps1 -RpiIp 192.168.50.2
```
Ele inicia os servidores `:8095` (Controle) e `:8096` (Vídeo) no Raspberry Pi 3 e abre automaticamente `http://192.168.50.2:8095` no navegador do Windows!

---

## 5. Como Ficou o Novo HTML Simplificado (`cockpit_occ_windows.html`)

Removemos todos os sensores submarinos fictícios (profundidade, temperatura, bateria, PWMs virtuais e despejos JSON crus) e organizamos a tela em **apenas 3 colunas limpas e autoexplicativas**:

1. **Coluna 1 (Esquerda) — Conexões Reais & Escolha de Rota:**
   - Mostra os **3 cartões físicos** (`🔌 Rota 1 Cabo Direto`, `🛰️ Rota 2 Celular Satélite`, `📷 Câmera do ROV USB`) com status claro (`Conectado` / `Desconectado`) e vazão em `KB/s`;
   - Os **4 botões grandes de rota** + chave simples **`🌊 Simular distância marítima`**.
2. **Coluna 2 (Centro) — Câmera Submarina Ao Vivo & 3 Métricas Essenciais:**
   - Botões diretos **`▶️ Ligar Câmera`** e **`⏹️ Parar`** (opções técnicas de URL ficam guardadas em `⚙️ Opções da câmera`);
   - Tela ampla de vídeo + **Cronômetro `00:00.000`**;
   - Só os **3 KPIs que importam para a banca**: **Latência Comando (RTT)**, **Mediana (P50) / P95** e **Taxa de Vídeo (`FPS · Mbps`)**.
3. **Coluna 3 (Direita) — Pilotagem, 8 LEDs e Contingência (Rota 8):**
   - **Faixa explicativa colorida** dizendo em português claro o que está acontecendo no ROV;
   - Teclado `W, A, S, D, Q, E, Espaço` + **Espelho visual dos 8 LEDs**;
   - Botão **`🔓 CONFIRMAR RETOMADA DE CONTROLE`** + **4 botões rápidos de teste para o Pitch** (`Operação Normal`, `Cabo Lento >150 ms`, `Congelar Câmera`, `Cortar Sinal -> Rota 8`).
