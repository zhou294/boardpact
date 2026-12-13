#include "board_config.h"
#include "ch32v20x.h"

static void gpio_init(void)
{
    GPIO_InitTypeDef gpio = {0};
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);

    gpio.GPIO_Pin = KEY_PIN;
    gpio.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_Init(KEY_PORT, &gpio);

    gpio.GPIO_Pin = LED_I2C_SCL_PIN;
    gpio.GPIO_Mode = GPIO_Mode_AF_OD;
    GPIO_Init(LED_I2C_SCL_PORT, &gpio);
    gpio.GPIO_Pin = LED_I2C_SDA_PIN;
    GPIO_Init(LED_I2C_SDA_PORT, &gpio);
}

static void ht16k33_init(void)
{
    uint8_t cmd = 0x21;
    HAL_I2C_Master_Transmit(&hi2c1, HT16K33_ADDR << 1, &cmd, 1, 100);
}

int main(void)
{
    gpio_init();
    ht16k33_init();
    for (;;) { }
}
