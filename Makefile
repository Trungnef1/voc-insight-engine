test:
	PYTHONPATH=src python -m unittest discover -s tests -v

validate-sample:
	PYTHONPATH=src python -m voc.cli validate data/sample/service_case_feedback.csv service_case_feedback

web:
	PYTHONPATH=src python -m voc.web.app --host 127.0.0.1 --port 8000
