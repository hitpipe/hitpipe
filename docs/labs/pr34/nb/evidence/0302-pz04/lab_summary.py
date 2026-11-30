"""Training-only summary of the local diagnostic session."""


def summarize(observations):
    failed = sum(row.error is not None for row in observations)
    return {"successful": len(observations) - failed, "failed": failed}
