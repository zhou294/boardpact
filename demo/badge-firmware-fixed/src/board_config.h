/*
 * BoardPact demo firmware — fixed reference (CH32V203C8T6 badge)
 * This is the "after" tree; BoardPact should report a clean audit.
 */
#ifndef BOARD_CONFIG_H
#define BOARD_CONFIG_H

#define LED_I2C_SCL_PIN   GPIO_Pin_6
#define LED_I2C_SCL_PORT  GPIOB
#define LED_I2C_SDA_PIN   GPIO_Pin_7
#define LED_I2C_SDA_PORT  GPIOB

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

#define KEY_PIN           GPIO_Pin_0
#define KEY_PORT          GPIOA

#define HT16K33_ADDR      0x70

#endif
