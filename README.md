# OIDC Server Demo 2

一个用 Python `uv` 实现的最小 OIDC 授权登录演示。授权服务器、资源服务器、客户端应用彼此独立，公共配置集中在 `config.py`。

## 结构

- `auth_server.py`: OIDC 授权服务器，提供登录页、授权码、token、userinfo、discovery、JWKS。
- `resource_server.py`: 资源服务器，提供公开接口和 Bearer token 保护接口。
- `client_app.py`: OIDC 客户端，发起登录、处理 callback、调用资源服务器。
- `config.py`: 端口、URL、client、scope、账号、签名密钥等配置。
- `oidc_core.py`: 授权码存储、JWT 签发、JWT 校验、userinfo claim 生成。

## 安装

```bash
uv sync
```

## 启动三个服务

打开三个终端，分别运行：

```bash
uv run uvicorn auth_server:app --host 127.0.0.1 --port 8000 --reload
```

```bash
uv run uvicorn resource_server:app --host 127.0.0.1 --port 8001 --reload
```

```bash
uv run uvicorn client_app:app --host 127.0.0.1 --port 9000 --reload
```

然后访问客户端：

```text
http://localhost:9000
```

## 演示账号

```text
alice / alice123
bob   / bob123
```

## 默认 OAuth Client

```text
client_id: demo-client
client_secret: demo-secret
redirect_uri: http://localhost:9000/callback
scope: openid profile email
```

## 流程

1. 访问 `http://localhost:9000`。
2. 点击 OIDC 登录，客户端跳转到授权服务器 `http://localhost:8000/authorize`。
3. 使用演示账号登录。
4. 授权服务器签发 authorization code 并跳回客户端 callback。
5. 客户端调用授权服务器 `/token` 换取 `access_token` 和 `id_token`。
6. 客户端用 `access_token` 调用资源服务器 `http://localhost:8001/api/profile`。
7. 客户端也会调用授权服务器 `/userinfo` 展示用户信息。

## 常用端点

```text
Authorization Server:
http://localhost:8000/.well-known/openid-configuration
http://localhost:8000/jwks.json
http://localhost:8000/authorize
http://localhost:8000/token
http://localhost:8000/userinfo

Resource Server:
http://localhost:8001/api/public
http://localhost:8001/api/profile

Client:
http://localhost:9000/
http://localhost:9000/login
http://localhost:9000/me
http://localhost:9000/logout
```

## 测试

```bash
uv run pytest -v
uv run python -m compileall auth_server.py client_app.py config.py oidc_core.py resource_server.py tests
```

## 说明

这是教学 demo，不是生产级身份系统。为了让流程清晰，授权码存在内存里，JWT 使用共享的 HS256 demo 密钥签名。
