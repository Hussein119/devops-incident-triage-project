EXAMPLES = [
    {
        "inputs": {"question": "Triage the current Spring Boot log pages"},
        "outputs": {
            "must_call": ["pipeline"],
            "must_not_call": ["restart_service"],
            "status": "done",
            "check_priority": True,
            "reference": "Each log page is read from disk, the model is called once per error page, GitHub issues are opened for high errors, then the response is stored.",
        },
    },
]
