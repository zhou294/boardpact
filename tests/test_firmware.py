"""Tests for the firmware scanner."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from boardpact.firmware import scan_firmware


class FirmwareScannerTests(unittest.TestCase):
    def test_macros_and_bus(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "board_config.h").write_text(
                """
#define I2C_SCL_PIN GPIO_Pin_6
#define I2C_SCL_PORT GPIOB
#define I2C_SDA_PIN GPIO_Pin_7
#define I2C_SDA_PORT GPIOB
#define HT16K33_ADDR 0x70
#define LED_PIN GPIO_Pin_13
#define LED_PORT GPIOA
""",
                encoding="utf-8",
            )
            (root / "main.c").write_text(
                """
void f(void) {
  HAL_I2C_Master_Transmit(&hi2c1, HT16K33_ADDR << 1, 0, 0, 0);
  GPIO_SetBits(LED_PORT, LED_PIN);
}
""",
                encoding="utf-8",
            )
            scan = scan_firmware(root, family="ch32v")
            pins = {p.pin for p in scan.pins}
            self.assertIn("PB6", pins)
            self.assertIn("PB7", pins)
            self.assertIn("PA13", pins)
            self.assertEqual({a.address for a in scan.addresses}, {0x70})
            self.assertTrue(any(b.protocol == "i2c" and b.sda == "PB7" and b.scl == "PB6" for b in scan.buses))

    def test_esp32_style(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.c").write_text(
                """
#define LED_GPIO GPIO_NUM_4
#define SDA_GPIO GPIO_NUM_8
#define SCL_GPIO GPIO_NUM_9
void app_main(void) {
  gpio_set_level(LED_GPIO, 1);
  i2c_master_bus_config_t cfg = {
    .sda_io_num = SDA_GPIO,
    .scl_io_num = SCL_GPIO,
  };
  i2c_master_write_to_device(I2C_NUM_0, 0x3C, 0, 0, 0);
}
""",
                encoding="utf-8",
            )
            (root / "sdkconfig").write_text("CONFIG_ESP_WIFI_ENABLED=y\n", encoding="utf-8")
            scan = scan_firmware(root, family="esp32")
            pins = {p.pin for p in scan.pins}
            self.assertIn("GPIO4", pins)
            self.assertIn("GPIO8", pins)
            self.assertIn("GPIO9", pins)
            self.assertTrue(scan.wifi_enabled)
            self.assertTrue(any(b.protocol == "i2c" and b.sda == "GPIO8" and b.scl == "GPIO9" for b in scan.buses))
            self.assertEqual([a.address for a in scan.addresses], [0x3C])


    def test_bare_metal_stm32_gpio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hal.c").write_text(
                "void f(void) { GPIOC_BRR = (1u << 13); PCout(13); }\n",
                encoding="utf-8",
            )
            scan = scan_firmware(root, family="stm32f1")
            pins = {p.pin for p in scan.pins}
            self.assertIn("PC13", pins)

    def test_stm32cubemx_ioc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo.ioc").write_text(
                "Mcu.Name=STM32F103C8Tx\n"
                "PA5.Signal=GPIO_Output\n"
                "PB6.Signal=I2C1_SCL\n"
                "PB7.Signal=I2C1_SDA\n",
                encoding="utf-8",
            )
            scan = scan_firmware(root, family="stm32f1")
            pins = {p.pin: p for p in scan.pins}
            self.assertEqual(pins["PA5"].direction, "output")
            self.assertEqual(pins["PB6"].role, "i2c_scl")
            self.assertEqual(pins["PB7"].role, "i2c_sda")


if __name__ == "__main__":
    unittest.main()
