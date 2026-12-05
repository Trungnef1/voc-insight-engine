.PHONY: test eval-at03 validate-sample web

test:
	PYTHONPATH=src python -m unittest discover -s tests -v

eval-at03:
	PYTHONPATH=src python -m voc.cli eval-at03

validate-sample:
	PYTHONPATH=src python -m voc.cli validate data/sample/service_case_feedback.csv service_case_feedback

web:
	PYTHONPATH=src python -m voc.web.app --host 127.0.0.1 --port 8000
