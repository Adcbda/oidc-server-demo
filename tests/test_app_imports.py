def test_all_fastapi_apps_import_and_register_routes():
    import auth_server
    import client_app
    import resource_server

    assert auth_server.app.title == "Demo OIDC Authorization Server"
    assert client_app.app.title == "Demo OIDC Client"
    assert resource_server.app.title == "Demo Resource Server"
