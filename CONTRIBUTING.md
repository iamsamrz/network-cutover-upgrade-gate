# Contributing

Use fictional cutover data. Check out Regression Comparator and Baseline Promoter v1.0.0 as sibling repositories, or set `CUTOVER_COMPARATOR` and `CUTOVER_PROMOTER` to the trusted released scripts.

```sh
python3 -m unittest discover -s tests -v
python3 -m pip install 'coverage==7.15.4'
python3 -m coverage erase
python3 -m coverage run -m unittest discover -s tests
python3 -m coverage combine
python3 -m coverage report --fail-under=95
```

CI runs Python 3.9 and 3.14, requires at least 95% combined line and branch coverage, and checks the selected Lab upgrade case. Record user-facing changes under [Unreleased](CHANGELOG.md#unreleased).
