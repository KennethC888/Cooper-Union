// AAPI LoRa modem  -  one sketch, two roles (see config.h)
//
// ROVER : Pi --UART frame--> ESP32 --LoRa--> base ; waits for ACK, retries,
//         reports ok/fail back to the Pi.
// BASE  : LoRa --> ESP32 --ACK back over LoRa--> and --USB frame--> laptop,
//         with RSSI/SNR appended.
//
// Library needed: RadioLib >= 6.0 (Arduino Library Manager).
// Board: "ESP32 Dev Module" (or your Heltec/TTGO board).

#include <SPI.h>
#include <RadioLib.h>
#include "config.h"

#define FRAME_START 0x7E
#define ACK_MAGIC   0xAC

#ifdef ROLE_ROVER
  #define HOST Serial2          // wires to the Raspberry Pi
  #define DBG(x) Serial.println(x)   // USB serial is free for debug on the rover
#else
  #define HOST Serial           // USB to the laptop: never print debug here
  #define DBG(x)
#endif

SX1276 radio = new Module(LORA_CS, LORA_DIO0, LORA_RST, RADIOLIB_NC);

volatile bool rxFlag = false;
void IRAM_ATTR onRxDone() { rxFlag = true; }

// ---------------------------------------------------------------- CRC / framing
uint16_t crc16(const uint8_t* d, size_t n) {
  uint16_t c = 0xFFFF;
  while (n--) {
    c ^= (uint16_t)(*d++) << 8;
    for (int i = 0; i < 8; i++) c = (c & 0x8000) ? (uint16_t)((c << 1) ^ 0x1021) : (uint16_t)(c << 1);
  }
  return c;
}

void sendFrame(const uint8_t* p, uint8_t n) {
  uint16_t c = crc16(p, n);
  HOST.write(FRAME_START);
  HOST.write(n);
  HOST.write(p, n);
  HOST.write((uint8_t)(c & 0xFF));
  HOST.write((uint8_t)(c >> 8));
  HOST.flush();
}

bool readFrame(uint8_t* out, size_t& len) {
  if (!HOST.available() || HOST.read() != FRAME_START) return false;
  HOST.setTimeout(100);
  uint8_t n, c[2];
  if (HOST.readBytes(&n, 1) < 1) return false;
  if (HOST.readBytes(out, n) < n) return false;
  if (HOST.readBytes(c, 2) < 2) return false;
  if (crc16(out, n) != (uint16_t)(c[0] | (c[1] << 8))) return false;
  len = n;
  return true;
}

// ---------------------------------------------------------------- radio helpers
int rxWait(uint8_t* buf, size_t maxLen, uint32_t timeoutMs, size_t* outLen) {
  rxFlag = false;
  radio.startReceive();
  uint32_t t0 = millis();
  while (!rxFlag) {
    if (millis() - t0 > timeoutMs) { radio.standby(); return RADIOLIB_ERR_RX_TIMEOUT; }
    delay(1);
  }
  size_t n = radio.getPacketLength();
  if (n > maxLen) n = maxLen;
  *outLen = n;
  return radio.readData(buf, n);
}

void blink() { digitalWrite(LED_PIN, !digitalRead(LED_PIN)); }

void setup() {
  pinMode(LED_PIN, OUTPUT);
#ifdef ROLE_ROVER
  Serial.begin(115200);                                   // debug over USB
  HOST.begin(HOST_BAUD, SERIAL_8N1, ROVER_HOST_RX, ROVER_HOST_TX);
#else
  HOST.begin(HOST_BAUD);
#endif
  SPI.begin(LORA_SCK, LORA_MISO, LORA_MOSI, LORA_CS);
  int st = radio.begin(LORA_FREQ_MHZ, LORA_BW_KHZ, LORA_SF, LORA_CR, LORA_SYNC,
                       LORA_POWER_DBM, LORA_PREAMBLE);
  if (st != RADIOLIB_ERR_NONE) {
    DBG(String("Radio init FAILED, code ") + st + " - check wiring/pins in config.h");
    while (true) { blink(); delay(100); }   // fast blink = radio not found
  }
  radio.setCRC(true);
  radio.setPacketReceivedAction(onRxDone);
  DBG("Radio OK");
#ifdef ROLE_BASE
  radio.startReceive();
#endif
}

// ---------------------------------------------------------------- ROVER
#ifdef ROLE_ROVER
void handleHostPacket(uint8_t* buf, size_t len) {
  uint16_t seq = (len >= 3) ? (uint16_t)(buf[1] | (buf[2] << 8)) : 0;
  bool ok = false;
  if (len >= 4) {
    for (int t = 0; t < MAX_TX_ATTEMPTS && !ok; t++) {
      DBG(String("TX seq ") + seq + " attempt " + (t + 1));
      int st = radio.transmit(buf, len);
      blink();
      if (st == RADIOLIB_ERR_NONE) {
        uint8_t ack[8];
        size_t n = 0;
        if (rxWait(ack, sizeof(ack), ACK_TIMEOUT_MS, &n) == RADIOLIB_ERR_NONE &&
            n >= 3 && ack[0] == ACK_MAGIC && (uint16_t)(ack[1] | (ack[2] << 8)) == seq) {
          ok = true;
          break;
        }
      }
      delay(100 + random(300));              // random backoff before retrying
    }
  }
  DBG(ok ? "ACK received" : "FAILED after retries");
  uint8_t rep[3] = { (uint8_t)(ok ? 1 : 0), (uint8_t)(seq & 0xFF), (uint8_t)(seq >> 8) };
  sendFrame(rep, 3);
}

void loop() {
  uint8_t buf[255];
  size_t len = 0;
  if (readFrame(buf, len)) handleHostPacket(buf, len);
}
#endif

// ---------------------------------------------------------------- BASE
#ifdef ROLE_BASE
void loop() {
  if (!rxFlag) return;
  rxFlag = false;

  uint8_t buf[255];
  size_t n = radio.getPacketLength();
  if (n > 253) n = 253;                       // leave room for RSSI + SNR
  int st = radio.readData(buf, n);
  int8_t rssi = (int8_t)radio.getRSSI();
  int8_t snr  = (int8_t)radio.getSNR();

  if (st == RADIOLIB_ERR_NONE && n >= 4 && buf[0] != ACK_MAGIC) {
    uint8_t ack[3] = { ACK_MAGIC, buf[1], buf[2] };   // echo the sequence number
    radio.transmit(ack, 3);
    blink();
    buf[n]     = (uint8_t)rssi;
    buf[n + 1] = (uint8_t)snr;
    sendFrame(buf, (uint8_t)(n + 2));        // forward to the laptop
  }
  rxFlag = false;                            // ignore the TX-done interrupt from our ACK
  radio.startReceive();                      // back to listening
}
#endif
