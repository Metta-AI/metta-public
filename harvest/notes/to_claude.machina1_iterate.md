help me get harvest policy to score in machina_1 with uv run python 
@harvest/scripts/quick_eval_machina1.py | tee /tmp/machina1.log | grep -m 
myquery && pkill quick_eval_machina1.py and then querying the logs to see what 
went wrong to iterate and debug as you make changes and run that again.
