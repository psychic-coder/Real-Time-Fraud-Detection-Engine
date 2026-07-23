from app.core.model import OnlineFraudModel


def test_predict_proba_in_range_before_and_after_training():
    model = OnlineFraudModel()
    features = {"amount": 100.0, "error_orig": 5.0, "type_TRANSFER": 1.0}

    p0 = model.predict_proba_one(features)
    assert 0.0 <= p0 <= 1.0

    model.learn_one(features, 1)
    p1 = model.predict_proba_one(features)
    assert 0.0 <= p1 <= 1.0


def test_online_learning_moves_probability_right_direction():
    """A linearly-separable pattern should push P(fraud) up for the fraud
    signature and down for the legit signature after repeated learning."""
    model = OnlineFraudModel()

    fraud = {"amount": 10000.0, "error_orig": 500.0, "type_TRANSFER": 1.0, "orig_emptied": 1.0}
    legit = {"amount": 20.0, "error_orig": 0.0, "type_PAYMENT": 1.0, "orig_emptied": 0.0}

    for _ in range(300):
        model.learn_one(fraud, 1)
        model.learn_one(legit, 0)

    p_fraud = model.predict_proba_one(fraud)
    p_legit = model.predict_proba_one(legit)

    assert p_fraud > p_legit
    assert p_fraud > 0.6
    assert p_legit < 0.4


def test_learn_one_tolerates_various_label_types():
    model = OnlineFraudModel()
    f = {"amount": 1.0}
    for label in (0, 1, "0", "1", None):
        model.learn_one(f, label)
    assert 0.0 <= model.predict_proba_one(f) <= 1.0
