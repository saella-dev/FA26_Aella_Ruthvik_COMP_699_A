from itertools import permutations


def rank_sequences(ids, edges, valid, limit=10):
    if not 2 <= len(ids) <= 7 or len(set(ids)) != len(ids):
        raise ValueError('Select two to seven distinct records.')
    ranked = []
    for order in permutations(ids):
        if not valid(order):
            continue
        scores = [edges.get((a,b)) for a,b in zip(order,order[1:])]
        if any(s is None or s <= 0 for s in scores):
            continue
        ranked.append((order, round(sum(scores)/len(scores),2)))
    return sorted(ranked,key=lambda item:(-item[1],item[0]))[:limit]
