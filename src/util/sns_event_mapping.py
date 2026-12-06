def get_data_from_sns_event(sns_event: dict):
    """Extract data from SNS event. Events that were not delivered by SNS are returned untouched."""
    try:
        return sns_event['Records'][0]['Sns']['Message']
    except (KeyError, IndexError, TypeError):
        return sns_event
