from app.evaluation import top_k


def test_top_k():
    truth = {1:[3], 2:[4]}
    rankings = {1:[2,3]}
    assert top_k(rankings,truth,1) == 0
    assert top_k(rankings,truth,3) == .5
    assert top_k({}, {}, 5) is None
