"""Tests d'accès de base — B1 : le squelette démarre et les routes répondent."""


def test_index_accessible(client):
    """L'accueil répond 200 même si la base est vide."""
    r = client.get("/")
    assert r.status_code == 200


def test_404(client):
    r = client.get("/route-inexistante")
    assert r.status_code == 404


def test_admin_refuses_anonymous(client):
    """Un visiteur non connecté qui accède à /admin reçoit une redirection (login)."""
    r = client.get("/admin/")
    assert r.status_code in (302, 403)
