/*
 * BoardPact demo firmware — 32x8 LED badge (CH32V203C8T6)
 *
 * This file intentionally contains a few realistic "firmware drifted from
 * schematic" mistakes.  BoardPact should catch them before flashing.
 */
#ifndef BOARD_CONFIG_H
#define BOARD_CONFIG_H

/* --- LED matrix drivers: two HT16K33 on I2C1 / I2C2 (correct) --- */
#define LED_I2C_SCL_PIN   GPIO_Pin_6
#define LED_I2C_SCL_PORT  GPIOB
#define LED_I2C_SDA_PIN   GPIO_Pin_7
#define LED_I2C_SDA_PORT  GPIOB

/* --- LSM6DS3TR-C IMU on SPI1 (correct) --- */
#define IMU_CS_PIN        GPIO_Pin_12
#define IMU_CS_PORT       GPIOB
#define IMU_SCK_PIN       GPIO_Pin_13
#define IMU_SCK_PORT      GPIOB
#define IMU_MISO_PIN      GPIO_Pin_14
#define IMU_MISO_PORT     GPIOB
#define IMU_MOSI_PIN      GPIO_Pin_15
#define IMU_MOSI_PORT     GPIOB
#define IMU_INT1_PIN      GPIO_Pin_0
#define IMU_INT1_PORT     GPIOB

/* --- User key on PA0 (correct) --- */
#define KEY_PIN           GPIO_Pin_0
#define KEY_PORT          GPIOA

/* --- Status LED: copied from an older board, PA2 is NC here (BUG) --- */
#define STATUS_LED_PIN    GPIO_Pin_2
#define STATUS_LED_PORT   GPIOA

/* --- Debug LED reused from the SWD pins (BUG: PA13 is SWDIO) --- */
#define DEBUG_LED_PIN     GPIO_Pin_13
#define DEBUG_LED_PORT    GPIOA

/* --- Boot mode LED mapped onto BOOT1 (BUG: PB2 is a strapping pin) --- */
#define BOOT_LED_PIN      GPIO_Pin_2
#define BOOT_LED_PORT     GPIOB

/* --- Auxiliary I2C bus copied from another board (BUG: PB8/PB9 are NC) --- */
#define AUX_I2C_SDA_PIN   GPIO_Pin_8
#define AUX_I2C_SDA_PORT  GPIOB
#define AUX_I2C_SCL_PIN   GPIO_Pin_9
#define AUX_I2C_SCL_PORT  GPIOB

/* --- HT16K33 address: datasheet default is 0x70, this is 0x71 (BUG) --- */
#define HT16K33_ADDR      0x71

#endif /* BOARD_CONFIG_H */
