# Guia de Montagem e Execução da Bancada Física — Etapa 2 Presencial (HACKIES 2026 · Desafio 1)

Este diretório contém a implementação completa de **Hardware-in-the-Loop (HIL)** construída especificamente para a **Etapa 2 Presencial (03/12/2026 no IFF Campus Macaé — peso de 60% na Nota Final)**.

Toda a suíte foi desenhada para executar em **Raspberry Pi 4 + ESP32 + 2 Celulares (Multi-WAN) + Sensores**, cumprindo 100% do que foi prometido pela equipe na **Seção 6 (Tabela 5, p. 23)** e na **Seção 7.6 (Tabela 14, p. 36)** do Relatório Final submetido na Etapa 1.

---

## 1. Estrutura dos Arquivos Gerados

| Arquivo | Papel na Bancada da Etapa 2 |
| :--- | :--- |
| [esp32_rov_bancada_hil.ino](esp32_rov_bancada_hil/esp32_rov_bancada_hil.ino) | Firmware Arduino IDE para o **ESP32 (ROV Submarino)**: lê IMU `MPU6050` (I2C) + potenciômetro/sensor de profundidade (com fallback hidrodinâmico automático), valida pacotes contra *replay* (`SEQ`), executa a máquina de estados de 5 níveis e exige confirmação explícita (`CONFIRM_RESUME`) após disparo do Watchdog de $1,50\text{ s}$. |
| [configurar_rede_netem_qos.sh](configurar_rede_netem_qos.sh) | Script Linux (`tc netem` + `htb`/`fq_codel` + `iptables DSCP 46 EF`) para o **Raspberry Pi 4**: transforma dois celulares (`wlan0` Wi-Fi Hotspot + `usb0` USB Tethering) em um emulador determinístico das Rotas 1 a 5 (incluindo a **Rota 4 Assimétrica**). |
| [rpi_gateway_borda.py](rpi_gateway_borda.py) | Gateway SD-WAN e Servidor HTTP/JSON (`porta 8080`) no **Raspberry Pi 4**: comunica-se via USB/Serial com o ESP32, mede **Idade do Comando ($\downarrow$)** e **Idade da Imagem ($\uparrow$)** separadamente, calcula **Mediana (P50)** e **Percentil 95 (P95)**, lê carga real de CPU (`/proc/stat`) e injeta os 4 modos de falha da Tabela 5. |
| [cockpit_ao_vivo.html](cockpit_ao_vivo.html) | **Cockpit Ao Vivo do Operador (OCC Macaé)**: funciona tanto conectado ao Raspberry Pi (`http://localhost:8080`) quanto aberto diretamente no navegador (`file://`). Inclui cronômetro visual de milissegundos + visualização de webcam para medição de latência *glass-to-glass*, botões dos 4 modos de falha e botão de **Confirmação Explícita de Retomada**. |
| [ensaios_etapa2_avaliacao.py](ensaios_etapa2_avaliacao.py) | Gerador automatizado de evidências da Etapa 2: executa $N=250$ ciclos por rota e a simulação temporal a $50\text{ Hz}$ dos 4 modos de falha, gerando CSVs, gráficos PNG e o relatório técnico em `resultados_etapa2/`. |

---

## 2. Diagrama de Ligação Física (Pinagem ESP32 $\leftrightarrow$ Sensores $\leftrightarrow$ Raspberry Pi 4)

```mermaid
flowchart LR
    subgraph OCC["Notebook OCC Macaé"]
        HTML["cockpit_ao_vivo.html\n(Painel + Cronômetro ms)"]
    end

    subgraph WAN["2 Celulares (Multi-WAN)"]
        CEL1["Celular 1 (wlan0)\n5G/LTE -> Comando (Downlink)"]
        CEL2["Celular 2 (usb0)\nEmula LEO -> Vídeo (Uplink)"]
    end

    subgraph RPI["Raspberry Pi 4 (Superfície + Rota 8)"]
        GW["rpi_gateway_borda.py\n+ configurar_rede_netem_qos.sh"]
        CAM["Webcam USB / Câmera\n(Apontada p/ Cronômetro)"]
    end

    subgraph ESP["ESP32 (ROV Submarino - Umbilical USB/UART)"]
        FW["esp32_rov_bancada_hil.ino"]
        IMU["Sensor IMU MPU6050\nSDA=GPIO21 | SCL=GPIO22"]
        POT["Potenciômetro Profundidade\nADC=GPIO34"]
        LEDS["LEDs / ESCs Propulsores\nGPIO 25, 26, 27"]
    end

    HTML <-->|"Wi-Fi Hotspot"| CEL1
    HTML <-->|"Tethering USB"| CEL2
    CEL1 <--> GW
    CEL2 <--> GW
    CAM --> GW
    GW <-->|"Cabo USB Serial 115200 bps"| FW
    IMU --> FW
    POT --> FW
    FW --> LEDS
```

### Tabela Rápida de Pinos do ESP32 (Opcional — funciona mesmo sem sensores plugados)
- **MPU6050 (I2C):** `VCC -> 3V3`, `GND -> GND`, `SDA -> GPIO 21`, `SCL -> GPIO 22` *(se desconectado, o firmware ativa automaticamente o modelo hidrodinâmico embarcado)*.
- **Sensor de Pressão / Potenciômetro (Profundidade):** cursor central no `GPIO 34` *(se deixado aberto, o firmware usa a malha virtual interna)*.
- **Saídas PWM / LEDs de Status:** `GPIO 2` (LED de Failsafe Rota 8), `GPIO 25` (Propulsor Bombordo), `GPIO 26` (Propulsor Boreste), `GPIO 27` (Propulsor Vertical Heave).

---

## 3. Como Executar Agora (Passo a Passo)

### Passo 1 — Gerar todos os relatórios, estatísticas P50/P95 e gráficos da Etapa 2
```bash
python3 poc_etapa2_bancada/ensaios_etapa2_avaliacao.py
```

### Passo 2 — Rodar o auto-teste rápido do Gateway e da Máquina de Estados (Tabela 5)
```bash
python3 poc_etapa2_bancada/rpi_gateway_borda.py --self-test
```

### Passo 3 — Iniciar o Servidor Ao Vivo da Bancada e abrir o Cockpit Interativo
```bash
python3 poc_etapa2_bancada/rpi_gateway_borda.py --port 8080
```
Em seguida, abra `http://localhost:8080` no navegador (ou abra diretamente o arquivo `poc_etapa2_bancada/cockpit_ao_vivo.html` com duplo-clique).

### Passo 4 — (No Raspberry Pi 4 com Linux) Ativar a modelagem de tráfego `tc netem` + QoS `DSCP 46`
```bash
sudo bash poc_etapa2_bancada/configurar_rede_netem_qos.sh status
sudo bash poc_etapa2_bancada/configurar_rede_netem_qos.sh rota4 wlan0 usb0
```
*(Em qualquer PC sem permissão root, adicione `--dry-run` ao final para inspecionar os comandos exatos do kernel Linux).*
