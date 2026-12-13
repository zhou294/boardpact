Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Huihui Desktop")
$s.Rate = -1
$s.Volume = 100
$s.SetOutputToWaveFile("C:\Users\34172\.zcode\workspace\draft-91f962b6-96f1-4e04-905b-31d664e9cff0\boardpact\demo\narration.wav")
$text = @"
BoardPact 板约，让 AI 写的固件，永远对得上原理图。
第一步，检查嘉立创EDA专业版 CLI 环境。
第二步，从真实的 .eprj3 工程提取板级契约，得到微控制器引脚、网络和总线。
第三步，审计故意写错的固件，七个错误、一个警告，每条都带文件和行号。
第四步，修复版固件回归，零错误、零警告。
第五步，改版影响分析，定位受影响的固件代码行。
演示结束，所有命令均为真实执行。
"@
$s.Speak($text)
$s.Dispose()
