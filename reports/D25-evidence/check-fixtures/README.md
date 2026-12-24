# D25 v3 checker fixtures

这些目录只保留 `evidence/store-posters.json`（v3 证据）作为检查器输入样例；图片已删除以控制仓库体积。

重建完整文件并复跑检查器：

```bash
PY=/opt/homebrew/Caskroom/miniconda/base/bin/python3
$PY reports/D25-evidence/tools/build_check_fixtures.py
$PY -m pi_factory.posters check reports/D25-evidence/check-fixtures/casino-d25fixture --strict --no-ocr
$PY -m pi_factory.posters check reports/D25-evidence/check-fixtures/arcade-d25fixture --strict --no-ocr
$PY -m pi_factory.posters check reports/D25-evidence/check-fixtures/puzzle-d25fixture --strict --no-ocr
$PY -m pi_factory.posters check reports/D25-evidence/check-fixtures/casino-d25fixture-bad --strict --no-ocr
```

已保存的正例/反例输出见 `reports/D25-evidence/checker/`。
