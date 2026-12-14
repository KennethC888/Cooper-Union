#pragma once
// =====================================================================
//  AAPI LoRa modem - configuration.  Edit this file, then flash.
//  Flash TWICE: once with ROLE_ROVER, once with ROLE_BASE.
// =====================================================================

// ---- 1. ROLE (enable exactly one) ----------------------------------
#define ROLE_ROVER      // ESP32 on the rover, UART wires to the Raspberry Pi
//#define ROLE_BASE     // ESP32 at the base station, USB cable to the laptop

// ---- 2. BOARD (enable exactly one) ---------------------------------
#define BOARD_GENERIC   // bare SX1276/SX1278 module wired to a plain ESP32 dev board
//#define BOARD_HELTEC_V2 // Heltec WiFi LoRa 32 V1/V2 or TTGO LoRa32 (SX127x on board)
// NOTE: boards with an SX1262 (e.g. Heltec V3) need `SX1262` instead of `SX1276`
//       in lora_modem.ino and different pins.  Verify pins against YOUR board's pinout.

#if defined(BOARD_GENERIC)
  // Wire: SCK->18  MISO->19  MOSI->23  NSS->5  DIO0->26  RST->14  3V3, GND
  #define LORA_SCK   18
  #define LORA_MISO  19
  #define LORA_MOSI  23
  #define LORA_CS    5
  #define LORA_DIO0  26
  #define LORA_RST   14
  #define LED_PIN    2
#elif defined(BOARD_HELTEC_V2)
  #define LORA_SCK   5
  #define LORA_MISO  19
  #define LORA_MOSI  27
  #define LORA_CS    18
  #define LORA_DIO0  26
  #define LORA_RST   14
  #define LED_PIN    25
#else
  #error "Select a BOARD in config.h"
#endif

// ---- 3. RADIO (must be IDENTICAL on rover and base) ----------------
#define LORA_FREQ_MHZ   915.0   // US ISM. Use 868.0 (EU) / 433.0 only if your module + law match
#define LORA_BW_KHZ     125.0
#define LORA_SF         7       // 7 = short airtime. Raise to 9-10 for more range (slower)
#define LORA_CR         5       // coding rate 4/5
#define LORA_SYNC       0x12    // private network sync word
#define LORA_POWER_DBM  14
#define LORA_PREAMBLE   8

// ---- 4. LINK BEHAVIOUR ---------------------------------------------
#define ACK_TIMEOUT_MS    1500
#define MAX_TX_ATTEMPTS   5

// ---- 5. HOST LINK ---------------------------------------------------
#define HOST_BAUD         115200
#define ROVER_HOST_RX     16    // ESP32 GPIO16 <- Pi GPIO14 (TXD)
#define ROVER_HOST_TX     17    // ESP32 GPIO17 -> Pi GPIO15 (RXD)
