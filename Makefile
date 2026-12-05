.PHONY: test eval-at03 benchmark benchmark-quick validate-sample web

test:
	PYTHONPATH=src python -m unittest discover -s tests -v

eval-at03:
	PYTHONPATH=src python -m voc.cli eval-at03

benchmark-quick:
	PYTHONPATH=src python scripts/benchmark_nfr.py --quick

benchmark:
	PYTHONPATH=src python scripts/benchmark_nfr.py --initial 10000 --daily 1000 --workspace 50000 --sessions 5 --interactions 200

validate-sample:
	PYTHONPATH=src python -m voc.cli validate data/sample/service_case_feedback.csv service_case_feedback

web:
	PYTHONPATH=src python -m voc.web.app --host 127.0.0.1 --port 8000
