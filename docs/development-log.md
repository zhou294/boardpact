# 开发记录

本项目于 **2026-12-13** 在赛事期间立项开发（赛事报名期：2026-12-03 — 2027-02-12）。首个提交开始即保留真实 Git 历史，后续按功能/修复持续提交。

## 提交记录

- 2026-12-13 22:01:58 +0800  b0f6591  docs: set intended GitHub repository to gopsc/boardpact
- 2026-12-13 21:59:05 +0800  8e80861  docs: refresh development log
- 2026-12-13 21:58:47 +0800  72c6875  docs: align competition copy with acceptance cases
- 2026-12-13 21:57:59 +0800  cd929de  docs: refresh development log
- 2026-12-13 21:57:50 +0800  d8d8b93  docs: add target acceptance table, runnable cases and video script
- 2026-12-13 21:49:19 +0800  db72578  feat: recognize bare-metal STM32 GPIO idioms and filter vendor headers
- 2026-12-13 21:38:36 +0800  7124317  feat: import legacy epro2 packages and improve board inference
- 2026-12-13 21:30:22 +0800  16680e4  feat: add 294-component badge demo and audit fixtures
- 2026-12-13 21:30:02 +0800  17e60e2  ci: add GitHub Actions workflow
- 2026-12-13 21:30:02 +0800  77be3d1  docs: add README, competition copy and report preview
- 2026-12-13 21:30:02 +0800  5b7ad66  test: add contract, firmware, rule, diff and MCP tests
- 2026-12-13 21:30:01 +0800  86b7398  feat: add MCP server and Agent Skill
- 2026-12-13 21:30:01 +0800  c54626c  feat: audit firmware against board contracts
- 2026-12-13 21:30:01 +0800  6a04531  feat: extract board contracts from JLCEDA .eprj3 netlists
- 2026-12-13 21:30:00 +0800  820b25a  chore: initialize BoardPact project

## 开发原则

- 每个功能提交都包含可运行代码与对应测试；
- `demo/badge.contract.json` 为真实运行产物，不是手写预设结果；
- 任何规则改动必须通过 `python -m unittest discover -s tests -v` 和 `python tests/cases/run_all.py`；
- 参赛仓库将从本记录继续迭代，不在截止日期前一次性上传。
