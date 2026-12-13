#include "board_config.h"
#include "ch32v20x.h"

static GPIO_InitTypeDef gpio_init_structure;

static void gpio_init(void)
{
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);

    gpio_init_structure.GPIO_Pin = STATUS_LED_PIN;
    gpio_init_structure.GPIO_Mode = GPIO_Mode_Out_PP;
    gpio_init_structure.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(STATUS_LED_PORT, &gpio_init_structure);

    gpio_init_structure.GPIO_Pin = DEBUG_LED_PIN;
    GPIO_Init(DEBUG_LED_PORT, &gpio_init_structure);

    gpio_init_structure.GPIO_Pin = BOOT_LED_PIN;
    GPIO_Init(BOOT_LED_PORT, &gpio_init_structure);

    gpio_init_structure.GPIO_Pin = KEY_PIN;
    gpio_init_structure.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_Init(KEY_PORT, &gpio_init_structure);
}

static void i2c_init(void)
{
    I2C_InitTypeDef i2c_init_structure = {0};

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_I2C1, ENABLE);

    GPIO_InitStructure.GPIO_Pin = AUX_I2C_SCL_PIN;
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_OD;
    GPIO_Init(AUX_I2C_SCL_PORT, &GPIO_InitStructure);

    GPIO_InitStructure.GPIO_Pin = AUX_I2C_SDA_PIN;
    GPIO_Init(AUX_I2C_SDA_PORT, &GPIO_InitStructure);

    i2c_init_structure.I2C_ClockSpeed = 400000;
    i2c_init_structure.I2C_Mode = I2C_Mode_I2C;
    I2C_Init(I2C1, &i2c_init_structure);
}

static void ht16k33_reset(void)
{
    uint8_t cmd = 0x21; /* oscillator on */
    HAL_I2C_Master_Transmit(&hi2c1, HT16K33_ADDR << 1, &cmd, 1, 100);
}

int main(void)
{
    gpio_init();
    i2c_init();
    ht16k33_reset();

    for (;;) {
        GPIO_WriteBit(STATUS_LED_PORT, STATUS_LED_PIN, Bit_SET);
        Delay_Ms(200);
        GPIO_WriteBit(STATUS_LED_PORT, STATUS_LED_PIN, Bit_RESET);
        Delay_Ms(800);
    }
}
