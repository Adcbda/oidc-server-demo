# OIDC / OAuth2 标准接口文档

本文整理 OAuth2 与 OpenID Connect（OIDC）在授权登录场景中常见的标准接口、输入、输出和来源。OAuth2 解决“授权访问资源”的问题；OIDC 构建在 OAuth2 之上，增加“用户身份认证”和 `id_token`。

## 1. 角色

| 角色 | 说明 |
| --- | --- |
| Resource Owner | 资源拥有者，通常是最终用户 |
| Client / Relying Party | 客户端应用，例如 Gitea 作为 OIDC 登录客户端 |
| Authorization Server / OpenID Provider | 授权服务器 / 身份提供方，负责登录、授权、发 token |
| Resource Server | 资源服务器，接收 `access_token` 并返回受保护资源 |

来源：OAuth2 角色定义见 RFC 6749 Section 1.1；OAuth2 抽象流程见 RFC 6749 Section 1.2。

## 2. 标准接口总览

| 接口 | 协议 | 所属服务 | 必需性 | 用途 |
| --- | --- | --- | --- | --- |
| `GET /.well-known/openid-configuration` | OIDC Discovery | 认证服务 | OIDC 自动发现常用必需 | 让客户端发现 issuer、授权端点、token 端点、userinfo、jwks 等 |
| `GET/POST /authorize` | OAuth2 + OIDC | 认证服务 | 授权码流程必需 | 浏览器跳转登录并返回 authorization code |
| `POST /token` | OAuth2 + OIDC | 认证服务 | 授权码流程必需 | 用 authorization code 换 `access_token`、`id_token`、可选 `refresh_token` |
| `GET/POST /userinfo` | OIDC | 认证服务或身份资源端点 | OIDC 获取用户资料时需要 | 用 `access_token` 获取用户 claims |
| `GET /jwks.json` 或其他 `jwks_uri` | JOSE / OIDC | 认证服务 | 使用 JWT 签名校验时需要 | 发布公钥集合，用于验证 `id_token` 等 JWT |
| 任意业务资源接口 | OAuth2 Bearer | 资源服务 | 业务需要时才有 | 用 `Authorization: Bearer ...` 访问受保护资源 |
| `POST /introspect` | OAuth2 Token Introspection | 认证服务 | 可选 | 资源服务查询 token 是否有效 |
| `POST /revoke` | OAuth2 Token Revocation | 认证服务 | 可选 | 撤销 access token 或 refresh token |

Gitea 作为 OIDC 客户端时，核心需要 Discovery、Authorization、Token、UserInfo 和 JWKS 这类身份登录接口；业务资源服务器接口不是 Gitea 登录本身的必需项。

来源：OAuth2 授权端点和 Token 端点见 RFC 6749 Section 3；OIDC 授权码流程见 OpenID Connect Core 1.0 Section 3.1；Discovery 端点见 OpenID Connect Discovery 1.0 Section 4；JWKS 数据结构见 RFC 7517；Gitea OIDC/OAuth2 端点和授权码流程说明见 Gitea OAuth2 Provider 文档。

## 3. 接口时序图

### 3.1 Gitea OIDC 授权码登录

这是 Gitea 接入 OIDC 登录时最核心的链路。Gitea 是 Client / Relying Party，认证服务是 Authorization Server / OpenID Provider。

```mermaid
sequenceDiagram
    autonumber
    actor User as 用户浏览器
    participant Gitea as Gitea<br/>OIDC Client
    participant OP as 认证服务<br/>OpenID Provider

    User->>Gitea: 访问登录页，点击 OIDC 登录
    Gitea->>OP: GET /.well-known/openid-configuration
    OP-->>Gitea: 返回 issuer、authorization_endpoint、token_endpoint、userinfo_endpoint、jwks_uri
    Gitea-->>User: 302 Redirect 到 /authorize<br/>response_type=code, scope=openid profile email, state, nonce
    User->>OP: GET /authorize
    OP-->>User: 返回登录/授权页面
    User->>OP: 提交用户名、密码和授权确认
    OP-->>User: 302 Redirect 到 Gitea callback<br/>code, state
    User->>Gitea: GET /user/oauth2/{name}/callback?code=...&state=...
    Gitea->>Gitea: 校验 state
    Gitea->>OP: POST /token<br/>grant_type=authorization_code, code, redirect_uri<br/>client_secret_basic
    OP-->>Gitea: 返回 access_token、id_token、token_type、expires_in
    Gitea->>OP: GET jwks_uri
    OP-->>Gitea: 返回 JWK Set
    Gitea->>Gitea: 验证 id_token 签名、iss、aud、exp、nonce
    Gitea->>OP: GET /userinfo<br/>Authorization: Bearer access_token
    OP-->>Gitea: 返回 sub、name、email 等 claims
    Gitea->>Gitea: 查找或创建本地用户，建立会话
    Gitea-->>User: 登录成功，进入 Gitea
```

来源：授权码流程见 RFC 6749 Section 4.1；OIDC Authorization Code Flow 见 OpenID Connect Core 1.0 Section 3.1；Discovery 见 OpenID Connect Discovery 1.0 Section 4；Bearer Token 使用见 RFC 6750 Section 2.1。

### 3.2 Authorization Endpoint 与 Token Endpoint 细节

这张图只聚焦 authorization code 如何从前端浏览器链路进入后端 token 交换链路。

```mermaid
sequenceDiagram
    autonumber
    actor Browser as 用户浏览器
    participant Client as Client 后端
    participant AS as Authorization Server

    Client-->>Browser: 302 到 authorization_endpoint
    Browser->>AS: GET /authorize?response_type=code&client_id=...&redirect_uri=...&scope=...&state=...
    AS->>AS: 校验 client_id、redirect_uri、response_type、scope
    AS-->>Browser: 登录和授权页面
    Browser->>AS: 提交登录和授权
    AS->>AS: 生成一次性 authorization code
    AS-->>Browser: 302 到 redirect_uri?code=...&state=...
    Browser->>Client: GET callback?code=...&state=...
    Client->>Client: 校验 state
    Client->>AS: POST /token<br/>grant_type=authorization_code&code=...&redirect_uri=...
    AS->>AS: 校验客户端认证、code、redirect_uri、过期时间、一次性使用
    AS-->>Client: access_token、id_token、refresh_token(可选)
```

来源：Authorization Endpoint 见 RFC 6749 Section 3.1；Token Endpoint 见 RFC 6749 Section 3.2；授权码请求和响应见 RFC 6749 Section 4.1.1 到 4.1.4。

### 3.3 UserInfo 获取用户资料

`/userinfo` 是 OIDC 定义的受保护资源端点。Gitea 通常用它拿 `sub`、`email`、`name`、`preferred_username` 等 claims。

```mermaid
sequenceDiagram
    autonumber
    participant Client as Client / Gitea
    participant OP as OpenID Provider

    Client->>OP: GET /userinfo<br/>Authorization: Bearer access_token
    OP->>OP: 校验 access_token、过期时间、scope
    alt token 有效
        OP-->>Client: 200 JSON claims<br/>sub、name、email、email_verified
    else token 缺失或无效
        OP-->>Client: 401 Unauthorized<br/>WWW-Authenticate: Bearer error="invalid_token"
    end
```

来源：UserInfo Endpoint 见 OpenID Connect Core 1.0 Section 5.3；Bearer Token 认证头见 RFC 6750 Section 2.1；Bearer 错误响应见 RFC 6750 Section 3。

### 3.4 JWKS 获取与 ID Token 验签

使用 `RS256`、`ES256` 等非对称签名时，客户端通过 `jwks_uri` 获取公钥并验证 `id_token`。实际系统通常会缓存 JWKS，并按 `kid` 选择密钥。

```mermaid
sequenceDiagram
    autonumber
    participant Client as Client / Gitea
    participant OP as OpenID Provider

    Client->>Client: 读取 id_token header.kid 和 alg
    Client->>OP: GET jwks_uri
    OP-->>Client: JWK Set
    Client->>Client: 按 kid 选择公钥
    Client->>Client: 验证 JWT 签名
    Client->>Client: 校验 iss、aud、exp、iat、nonce
    alt 验证通过
        Client->>Client: 接受身份认证结果
    else 验证失败
        Client->>Client: 拒绝登录
    end
```

来源：JWK Set 见 RFC 7517 Section 5；ID Token 校验要求见 OpenID Connect Core 1.0 Section 3.1.3.7；JWT 结构见 RFC 7519。

### 3.5 访问资源服务

资源服务接口不是 OIDC 登录的固定接口，但 OAuth2 的典型用途就是让客户端带 `access_token` 访问受保护 API。

```mermaid
sequenceDiagram
    autonumber
    participant Client as Client
    participant RS as Resource Server
    participant AS as Authorization Server

    Client->>RS: GET /api/profile<br/>Authorization: Bearer access_token
    alt JWT access_token
        RS->>RS: 本地验证签名、iss、aud、exp、scope
    else Opaque access_token
        RS->>AS: POST /introspect<br/>token=access_token
        AS-->>RS: active、sub、scope、aud、exp
    end
    alt token 有效且权限足够
        RS-->>Client: 200 业务资源 JSON
    else token 无效或权限不足
        RS-->>Client: 401/403<br/>WWW-Authenticate: Bearer error=...
    end
```

来源：OAuth2 访问受保护资源见 RFC 6749 Section 7；Bearer Token 用法和错误响应见 RFC 6750 Section 2、Section 3；Token Introspection 见 RFC 7662。

### 3.6 PKCE 授权码流程

PKCE 在授权请求中加入 `code_challenge`，在 token 请求中提交 `code_verifier`，用于防止 authorization code 被截获后被其他方换取 token。

```mermaid
sequenceDiagram
    autonumber
    actor Browser as 用户浏览器
    participant Client as Client
    participant AS as Authorization Server

    Client->>Client: 生成 code_verifier
    Client->>Client: 计算 code_challenge = BASE64URL(SHA256(code_verifier))
    Client-->>Browser: 302 到 /authorize<br/>code_challenge、code_challenge_method=S256
    Browser->>AS: GET /authorize
    AS->>AS: 保存 code_challenge 和授权请求上下文
    AS-->>Browser: 302 到 redirect_uri?code=...
    Browser->>Client: GET callback?code=...
    Client->>AS: POST /token<br/>code、code_verifier
    AS->>AS: 重新计算 code_challenge 并比较
    alt PKCE 校验通过
        AS-->>Client: access_token、id_token
    else PKCE 校验失败
        AS-->>Client: invalid_grant
    end
```

来源：PKCE 流程见 RFC 7636 Section 4；`code_challenge_methods_supported` 元数据见 RFC 8414 Section 2。

### 3.7 Refresh Token 与 Revocation

`refresh_token` 和 `/revoke` 都是可选能力。登录 Gitea 的基础 OIDC 链路不一定需要它们，但长期会话或主动解绑时会用到。

```mermaid
sequenceDiagram
    autonumber
    participant Client as Client
    participant AS as Authorization Server

    Client->>AS: POST /token<br/>grant_type=refresh_token&refresh_token=...
    AS->>AS: 校验 refresh_token、client、scope
    alt refresh_token 有效
        AS-->>Client: 新 access_token、可选新 refresh_token
    else refresh_token 无效
        AS-->>Client: invalid_grant
    end

    Client->>AS: POST /revoke<br/>token=refresh_token&token_type_hint=refresh_token
    AS->>AS: 撤销 token 或忽略未知 token
    AS-->>Client: 200 OK
```

来源：Refresh Token Grant 见 RFC 6749 Section 6；Token Revocation 见 RFC 7009。

## 4. Discovery 接口

### 请求

```http
GET /.well-known/openid-configuration HTTP/1.1
Host: auth.example.com
Accept: application/json
```

### 响应

```json
{
  "issuer": "https://auth.example.com",
  "authorization_endpoint": "https://auth.example.com/authorize",
  "token_endpoint": "https://auth.example.com/token",
  "userinfo_endpoint": "https://auth.example.com/userinfo",
  "jwks_uri": "https://auth.example.com/jwks.json",
  "response_types_supported": ["code"],
  "grant_types_supported": ["authorization_code"],
  "subject_types_supported": ["public"],
  "id_token_signing_alg_values_supported": ["RS256"],
  "scopes_supported": ["openid", "profile", "email"],
  "token_endpoint_auth_methods_supported": ["client_secret_basic"]
}
```

### 字段说明

OpenID Connect Discovery 对元数据字段有统一要求，字段不是任意约定。下面列出授权码登录最常用字段的标准必需性。

| 字段 | 标准必需性 | Gitea 授权码登录建议 | 说明 |
| --- | --- | --- | --- |
| `issuer` | REQUIRED | 必须 | 签发者标识，必须与 `id_token.iss` 一致 |
| `authorization_endpoint` | REQUIRED | 必须 | 授权端点 URL |
| `token_endpoint` | 条件必需 | 必须 | 除非只支持 Implicit Flow，否则必需；授权码流程必须有 |
| `userinfo_endpoint` | RECOMMENDED | 建议提供 | UserInfo 端点 URL；Gitea 常用它获取用户资料 |
| `jwks_uri` | REQUIRED | 必须 | JWK Set 公钥地址；用于验证 `id_token` 等 JWT 签名 |
| `response_types_supported` | REQUIRED | 必须 | 支持的响应类型，授权码流程至少应包含 `code` |
| `subject_types_supported` | REQUIRED | 必须 | 支持的 subject 类型，如 `public`、`pairwise` |
| `id_token_signing_alg_values_supported` | REQUIRED | 必须 | 支持的 ID Token 签名算法；标准要求包含 `RS256` |
| `scopes_supported` | RECOMMENDED | 建议提供 | 支持的 scope；服务端必须支持 `openid`，若支持 `profile`、`email` 建议列出 |
| `grant_types_supported` | OPTIONAL | 建议提供 | 支持的 grant type；省略时默认包含 `authorization_code` 和 `implicit` |
| `token_endpoint_auth_methods_supported` | OPTIONAL | 建议提供 | 支持的客户端认证方式；省略时默认 `client_secret_basic` |
| `claims_supported` | RECOMMENDED | 可选 | 可返回的 claims，如 `sub`、`name`、`email` |
| `code_challenge_methods_supported` | OAuth2 元数据，可选 | 若支持 PKCE 建议提供 | 支持的 PKCE 方法，如 `S256` |

`token_endpoint` 是“条件必需”而不是无条件 REQUIRED：OpenID Connect Discovery 规定，除非 OP 只使用 Implicit Flow，否则它是必需的。对 Gitea 这种授权码登录场景来说，它就是实际必需项。

最小可用的 Gitea OIDC Discovery 响应建议至少包含：

```json
{
  "issuer": "https://auth.example.com",
  "authorization_endpoint": "https://auth.example.com/authorize",
  "token_endpoint": "https://auth.example.com/token",
  "userinfo_endpoint": "https://auth.example.com/userinfo",
  "jwks_uri": "https://auth.example.com/jwks.json",
  "response_types_supported": ["code"],
  "subject_types_supported": ["public"],
  "id_token_signing_alg_values_supported": ["RS256"],
  "scopes_supported": ["openid", "profile", "email"],
  "grant_types_supported": ["authorization_code"],
  "token_endpoint_auth_methods_supported": ["client_secret_basic"]
}
```

来源：OpenID Connect Discovery 1.0 Section 3、Section 4；OAuth2 Authorization Server Metadata 见 RFC 8414 Section 2 和 Section 3。

## 5. Authorization Endpoint

授权端点用于把用户浏览器重定向到认证服务完成登录和授权。OIDC 授权码流程中，`scope` 必须包含 `openid`，否则只是 OAuth2 请求，不是 OIDC 认证请求。

### 请求

```http
GET /authorize?response_type=code
  &client_id=gitea
  &redirect_uri=https%3A%2F%2Fgitea.example.com%2Fuser%2Foauth2%2Foidc%2Fcallback
  &scope=openid%20profile%20email
  &state=random-state
  &nonce=random-nonce HTTP/1.1
Host: auth.example.com
```

| 参数 | 必需性 | 说明 |
| --- | --- | --- |
| `response_type` | 必需 | 授权码流程固定为 `code` |
| `client_id` | 必需 | 客户端 ID |
| `redirect_uri` | 条件必需 / 强烈建议 | 回调地址，必须与注册值匹配 |
| `scope` | OIDC 必需 | 必须包含 `openid`，常用 `profile email` |
| `state` | 推荐 | 防 CSRF，并在回调时原样返回 |
| `nonce` | OIDC 推荐 | 绑定认证请求和 `id_token`，防重放 |

### 成功响应

认证服务通过浏览器重定向回客户端：

```http
HTTP/1.1 302 Found
Location: https://gitea.example.com/user/oauth2/oidc/callback?code=AUTH_CODE&state=random-state
```

### 错误响应

如果可以安全重定向到客户端，则把错误参数带回 `redirect_uri`：

```http
HTTP/1.1 302 Found
Location: https://gitea.example.com/user/oauth2/oidc/callback?error=access_denied&state=random-state
```

常见错误字段：

| 字段 | 说明 |
| --- | --- |
| `error` | 错误码，如 `invalid_request`、`unauthorized_client`、`access_denied`、`unsupported_response_type` |
| `error_description` | 可选，人类可读错误说明 |
| `error_uri` | 可选，错误说明文档地址 |
| `state` | 请求里有 `state` 时应原样返回 |

来源：OAuth2 Authorization Endpoint 见 RFC 6749 Section 3.1 和 Section 4.1.1；授权码响应和错误响应见 RFC 6749 Section 4.1.2、4.1.2.1；OIDC 认证请求校验见 OpenID Connect Core 1.0 Section 3.1.2.1、3.1.2.2。

## 6. Token Endpoint

Token 端点由客户端后端直接调用，不经过用户浏览器。OIDC 授权码流程中，成功响应必须包含 `id_token`。

### 请求

```http
POST /token HTTP/1.1
Host: auth.example.com
Content-Type: application/x-www-form-urlencoded
Authorization: Basic base64(client_id:client_secret)

grant_type=authorization_code
&code=AUTH_CODE
&redirect_uri=https%3A%2F%2Fgitea.example.com%2Fuser%2Foauth2%2Foidc%2Fcallback
```

| 参数 | 必需性 | 说明 |
| --- | --- | --- |
| `grant_type` | 必需 | 授权码流程固定为 `authorization_code` |
| `code` | 必需 | 授权端点返回的 authorization code |
| `redirect_uri` | 条件必需 | 如果授权请求包含了 `redirect_uri`，这里必须相同 |
| `client_id` | 条件必需 | 如果不使用客户端认证，则请求体中需要带上 |
| `code_verifier` | PKCE 时必需 | 与授权请求里的 `code_challenge` 配对 |

客户端认证常见方式：

| 方法 | 说明 |
| --- | --- |
| `client_secret_basic` | 用 HTTP Basic 携带 `client_id:client_secret` |
| `client_secret_post` | 在表单中携带 `client_id` 和 `client_secret` |
| `private_key_jwt` | 用客户端私钥签 JWT 认证 |
| `none` | 公共客户端，无客户端密钥，通常应配合 PKCE |

### 成功响应

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store
Pragma: no-cache

{
  "access_token": "ACCESS_TOKEN",
  "token_type": "Bearer",
  "expires_in": 3600,
  "refresh_token": "REFRESH_TOKEN",
  "id_token": "ID_TOKEN_JWT",
  "scope": "openid profile email"
}
```

| 字段 | 说明 |
| --- | --- |
| `access_token` | 访问 UserInfo 或资源服务器的 token |
| `token_type` | 通常为 `Bearer` |
| `expires_in` | access token 有效期，单位秒 |
| `refresh_token` | 可选，用于刷新 token |
| `id_token` | OIDC 必需，JWT，表示用户身份认证结果 |
| `scope` | 可选，实际授予的 scope |

### 错误响应

```http
HTTP/1.1 400 Bad Request
Content-Type: application/json
Cache-Control: no-store
Pragma: no-cache

{
  "error": "invalid_grant",
  "error_description": "authorization code is invalid or expired"
}
```

常见错误码：`invalid_request`、`invalid_client`、`invalid_grant`、`unauthorized_client`、`unsupported_grant_type`、`invalid_scope`。

来源：OAuth2 Token Endpoint 见 RFC 6749 Section 3.2；授权码换 token 请求见 RFC 6749 Section 4.1.3；Token 成功响应和错误响应见 RFC 6749 Section 5.1、5.2；OIDC Token Endpoint 和 `id_token` 要求见 OpenID Connect Core 1.0 Section 3.1.3。

## 7. ID Token

`id_token` 是 OIDC 新增的身份令牌，通常是 JWT。客户端必须验证签名、`iss`、`aud`、`exp`、`iat`，并在使用 `nonce` 时验证 `nonce`。

### 常见 Claims

```json
{
  "iss": "https://auth.example.com",
  "sub": "user-123",
  "aud": "gitea",
  "exp": 1710003600,
  "iat": 1710000000,
  "nonce": "random-nonce",
  "name": "Alice Zhang",
  "email": "alice@example.com",
  "email_verified": true
}
```

| Claim | 说明 |
| --- | --- |
| `iss` | 签发者，必须等于 Discovery 里的 `issuer` |
| `sub` | 用户唯一标识，同一个 issuer 下应稳定且不复用 |
| `aud` | 接收方，通常包含客户端 `client_id` |
| `exp` | 过期时间 |
| `iat` | 签发时间 |
| `nonce` | 请求中带了 `nonce` 时应返回 |
| `name` | profile scope 下常见 |
| `email` | email scope 下常见 |
| `email_verified` | email 是否已验证 |

来源：ID Token 和认证流程见 OpenID Connect Core 1.0 Section 2、Section 3.1.3.7；JWT 数据格式见 RFC 7519。

## 8. UserInfo Endpoint

UserInfo 端点是 OIDC 定义的受保护资源端点。客户端用 `access_token` 调用它获取用户 claims。

### 请求

```http
GET /userinfo HTTP/1.1
Host: auth.example.com
Authorization: Bearer ACCESS_TOKEN
Accept: application/json
```

OIDC 要求 UserInfo Endpoint 支持 `GET` 和 `POST`。Bearer token 的推荐传递方式是 `Authorization` 请求头。

### 响应

```http
HTTP/1.1 200 OK
Content-Type: application/json

{
  "sub": "user-123",
  "name": "Alice Zhang",
  "preferred_username": "alice",
  "email": "alice@example.com",
  "email_verified": true
}
```

`sub` 是核心字段。其他字段取决于 scope 和服务端策略，例如：

| Scope | 常见 Claims |
| --- | --- |
| `openid` | `sub` |
| `profile` | `name`、`preferred_username`、`picture`、`profile` 等 |
| `email` | `email`、`email_verified` |
| `groups` | `groups`，常用于 Gitea 组映射 |

来源：UserInfo Endpoint 见 OpenID Connect Core 1.0 Section 5.3；Bearer token 使用方式见 RFC 6750 Section 2.1。

## 9. JWKS Endpoint

JWKS 端点发布 JWK Set，客户端用它按 `kid` 找到公钥，验证 `id_token` 或其他 JWT 的签名。

### 请求

```http
GET /jwks.json HTTP/1.1
Host: auth.example.com
Accept: application/json
```

### 响应

```json
{
  "keys": [
    {
      "kty": "RSA",
      "use": "sig",
      "kid": "rsa-key-1",
      "alg": "RS256",
      "n": "base64url-modulus",
      "e": "AQAB"
    }
  ]
}
```

| 字段 | 说明 |
| --- | --- |
| `keys` | JWK 数组 |
| `kty` | Key Type，如 `RSA`、`EC`、`OKP` |
| `use` | 用途，签名通常为 `sig` |
| `kid` | Key ID，JWT header 中通常也有 |
| `alg` | 算法，如 `RS256` |
| `n` / `e` | RSA 公钥参数 |

来源：JWK 和 JWK Set 见 RFC 7517 Section 4、Section 5；OIDC Discovery 中的 `jwks_uri` 见 OpenID Connect Discovery 1.0 Section 3。

## 10. 资源服务接口

资源服务接口不属于 OIDC 登录本身的固定端点。它们是业务 API，统一要求是接收并校验 `access_token`。

### 请求

```http
GET /api/profile HTTP/1.1
Host: resource.example.com
Authorization: Bearer ACCESS_TOKEN
```

### 成功响应

```json
{
  "subject": "user-123",
  "username": "alice",
  "scope": "openid profile email"
}
```

### 错误响应

```http
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer error="invalid_token"
Content-Type: application/json

{
  "error": "invalid_token"
}
```

资源服务校验 token 的方式常见有两种：

| 方式 | 说明 |
| --- | --- |
| 本地校验 JWT | 用 `jwks_uri` 公钥校验签名，再校验 `iss`、`aud`、`exp`、scope |
| 调用 introspection | 资源服务调用授权服务器 `/introspect` 查询 token 状态 |

来源：受保护资源访问和 access token 类型见 RFC 6749 Section 7；Bearer token 请求头和错误响应见 RFC 6750 Section 2.1、Section 3。

## 11. PKCE 参数

PKCE 用于降低 authorization code 被截获后的风险。公共客户端强烈建议使用，现代 OAuth2/OIDC 客户端也普遍启用。

### Authorization Endpoint 增加参数

| 参数 | 说明 |
| --- | --- |
| `code_challenge` | 由 `code_verifier` 计算得出 |
| `code_challenge_method` | 推荐 `S256` |

示例：

```http
GET /authorize?response_type=code
  &client_id=gitea
  &scope=openid%20profile%20email
  &redirect_uri=https%3A%2F%2Fgitea.example.com%2Fcallback
  &code_challenge=BASE64URL_SHA256
  &code_challenge_method=S256 HTTP/1.1
Host: auth.example.com
```

### Token Endpoint 增加参数

| 参数 | 说明 |
| --- | --- |
| `code_verifier` | 原始随机串，服务端重新计算并与 `code_challenge` 比较 |

来源：PKCE 见 RFC 7636 Section 4；Discovery 中 `code_challenge_methods_supported` 见 RFC 8414 Section 2。

## 12. Token Introspection Endpoint（可选）

资源服务无法本地验证 token，或 token 是 opaque token 时，可以调用 introspection。

### 请求

```http
POST /introspect HTTP/1.1
Host: auth.example.com
Content-Type: application/x-www-form-urlencoded
Authorization: Basic base64(resource-server-client:secret)

token=ACCESS_TOKEN&token_type_hint=access_token
```

### 响应

```json
{
  "active": true,
  "scope": "openid profile email",
  "client_id": "gitea",
  "username": "alice",
  "sub": "user-123",
  "aud": "resource-api",
  "iss": "https://auth.example.com",
  "exp": 1710003600,
  "iat": 1710000000
}
```

来源：OAuth2 Token Introspection 见 RFC 7662。

## 13. Token Revocation Endpoint（可选）

客户端可以请求撤销 refresh token 或 access token。

### 请求

```http
POST /revoke HTTP/1.1
Host: auth.example.com
Content-Type: application/x-www-form-urlencoded
Authorization: Basic base64(client_id:client_secret)

token=REFRESH_TOKEN&token_type_hint=refresh_token
```

### 响应

成功撤销或 token 原本无效时通常都返回 `200 OK`，避免泄露 token 状态。

来源：OAuth2 Token Revocation 见 RFC 7009。

## 14. 统一输入输出约定

| 场景 | 格式 |
| --- | --- |
| 授权端点请求 | Query String Serialization，通常是浏览器 `GET` 跳转；也可支持 `POST` |
| Token 请求 | `application/x-www-form-urlencoded`，HTTP `POST` |
| Token 响应 | JSON，`Content-Type: application/json` |
| UserInfo 请求 | `Authorization: Bearer ACCESS_TOKEN` |
| UserInfo 响应 | JSON claims |
| Discovery / JWKS 响应 | JSON |
| 错误响应 | 授权端点多为重定向参数；Token/UserInfo/API 多为 JSON 或 `WWW-Authenticate` header |

来源：OIDC 序列化方式见 OpenID Connect Core 1.0 Section 13；OAuth2 表单请求见 RFC 6749 Appendix B；Bearer token header 见 RFC 6750 Section 2.1。

## 15. 接口参数权威清单

本节只列标准文档明确规定的参数。标准没有规定的地方，明确写“无统一标准”或“超出规范范围”。本项目里的登录表单字段（如 `username`、`password`）是实现细节，不是 OAuth2/OIDC 标准接口参数。

### 15.0 URL 与 HTTP 方法总览

OAuth2/OIDC 并不要求所有端点都使用固定路径。除 Discovery 的 well-known 路径外，Authorization、Token、UserInfo、JWKS 等端点 URL 通常由 Discovery 响应中的元数据字段声明，客户端应读取这些 URL，而不是硬编码 `/authorize`、`/token`。

| 接口 | HTTP 方法 | URL / URL 来源 | URL 是否标准固定 | 来源 |
| --- | --- | --- | --- | --- |
| Discovery | `GET` | `https://{issuer}/.well-known/openid-configuration`；带 path issuer 时按 Discovery 规范组合 | 是，well-known 路径固定 | OpenID Connect Discovery 1.0 Section 4 |
| Authorization Endpoint | `GET` 或 `POST` | Discovery 响应的 `authorization_endpoint` | 否，由 OP 元数据声明 | OpenID Connect Discovery 1.0 Section 3；OpenID Connect Core 1.0 Section 3.1.2 |
| Token Endpoint | `POST` | Discovery 响应的 `token_endpoint` | 否，由 OP 元数据声明 | OpenID Connect Discovery 1.0 Section 3；RFC 6749 Section 3.2 |
| UserInfo Endpoint | `GET` 或 `POST` | Discovery 响应的 `userinfo_endpoint` | 否，由 OP 元数据声明 | OpenID Connect Discovery 1.0 Section 3；OpenID Connect Core 1.0 Section 5.3 |
| JWKS Endpoint | `GET` | Discovery 响应的 `jwks_uri` | 否，由 OP 元数据声明 | OpenID Connect Discovery 1.0 Section 3；RFC 7517 Section 5 |
| 资源服务接口 | 由业务 API 定义 | 业务资源服务器自定义 URL，如 `/api/profile` | 无统一标准 | RFC 6749 Section 7；RFC 6750 |
| Token Introspection Endpoint | `POST` | 授权服务器定义的 introspection endpoint；若通过元数据发布，字段通常为 `introspection_endpoint` | 否，由授权服务器定义/元数据声明 | RFC 7662 Section 2；RFC 8414 Section 2 |
| Token Revocation Endpoint | `POST` | 授权服务器定义的 revocation endpoint；若通过元数据发布，字段通常为 `revocation_endpoint` | 否，由授权服务器定义/元数据声明 | RFC 7009 Section 2；RFC 8414 Section 2 |

### 15.1 Discovery

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `GET` | `https://{issuer}/.well-known/openid-configuration` | OIDC Provider Configuration Request 的 well-known 地址；如果 issuer 包含 path component，Discovery 规范定义了具体拼接规则 | OpenID Connect Discovery 1.0 Section 4 |

请求参数：

| 位置 | 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| Path | `/.well-known/openid-configuration` | 必须使用该 well-known 位置 | 客户端用 HTTP `GET` 获取 OP 配置；规范没有定义 query/body 参数 | OpenID Connect Discovery 1.0 Section 4.1 |

响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `issuer` | REQUIRED | OP 的 Issuer Identifier；必须与 ID Token 的 `iss` 一致 | OpenID Connect Discovery 1.0 Section 3 |
| `authorization_endpoint` | REQUIRED | OP 的 OAuth2 Authorization Endpoint URL | OpenID Connect Discovery 1.0 Section 3 |
| `token_endpoint` | 条件 REQUIRED | 除非只使用 Implicit Flow，否则必需；授权码流程必需 | OpenID Connect Discovery 1.0 Section 3 |
| `userinfo_endpoint` | RECOMMENDED | OP 的 UserInfo Endpoint URL | OpenID Connect Discovery 1.0 Section 3 |
| `jwks_uri` | REQUIRED | JWK Set URL；用于验证 OP 签名 | OpenID Connect Discovery 1.0 Section 3 |
| `registration_endpoint` | RECOMMENDED | Dynamic Client Registration Endpoint URL | OpenID Connect Discovery 1.0 Section 3 |
| `scopes_supported` | RECOMMENDED | OP 支持的 scope 列表；服务端必须支持 `openid` | OpenID Connect Discovery 1.0 Section 3 |
| `response_types_supported` | REQUIRED | OP 支持的 OAuth2 `response_type` 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `response_modes_supported` | OPTIONAL | OP 支持的 `response_mode` 列表；省略时 Dynamic OP 默认 `["query", "fragment"]` | OpenID Connect Discovery 1.0 Section 3 |
| `grant_types_supported` | OPTIONAL | OP 支持的 OAuth2 grant type；省略时默认 `["authorization_code", "implicit"]` | OpenID Connect Discovery 1.0 Section 3 |
| `acr_values_supported` | OPTIONAL | 支持的 Authentication Context Class Reference 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `subject_types_supported` | REQUIRED | 支持的 Subject Identifier 类型，如 `public`、`pairwise` | OpenID Connect Discovery 1.0 Section 3 |
| `id_token_signing_alg_values_supported` | REQUIRED | ID Token JWS 签名算法列表；规范要求包含 `RS256` | OpenID Connect Discovery 1.0 Section 3 |
| `id_token_encryption_alg_values_supported` | OPTIONAL | ID Token JWE `alg` 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `id_token_encryption_enc_values_supported` | OPTIONAL | ID Token JWE `enc` 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `userinfo_signing_alg_values_supported` | OPTIONAL | UserInfo JWT 响应签名算法列表 | OpenID Connect Discovery 1.0 Section 3 |
| `userinfo_encryption_alg_values_supported` | OPTIONAL | UserInfo JWT 响应 JWE `alg` 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `userinfo_encryption_enc_values_supported` | OPTIONAL | UserInfo JWT 响应 JWE `enc` 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `request_object_signing_alg_values_supported` | OPTIONAL | Request Object 签名算法列表 | OpenID Connect Discovery 1.0 Section 3 |
| `request_object_encryption_alg_values_supported` | OPTIONAL | Request Object JWE `alg` 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `request_object_encryption_enc_values_supported` | OPTIONAL | Request Object JWE `enc` 列表 | OpenID Connect Discovery 1.0 Section 3 |
| `token_endpoint_auth_methods_supported` | OPTIONAL | Token Endpoint 客户端认证方式；省略时默认 `client_secret_basic` | OpenID Connect Discovery 1.0 Section 3 |
| `token_endpoint_auth_signing_alg_values_supported` | OPTIONAL | `private_key_jwt` / `client_secret_jwt` 认证时支持的 JWS 算法 | OpenID Connect Discovery 1.0 Section 3 |
| `display_values_supported` | OPTIONAL | 支持的 `display` 参数值 | OpenID Connect Discovery 1.0 Section 3 |
| `claim_types_supported` | OPTIONAL | 支持的 Claim Type；省略时仅支持 `normal` Claims | OpenID Connect Discovery 1.0 Section 3 |
| `claims_supported` | RECOMMENDED | OP 可能返回的 Claim 名称列表；可因隐私原因不完整 | OpenID Connect Discovery 1.0 Section 3 |
| `service_documentation` | OPTIONAL | 面向开发者的服务文档 URL | OpenID Connect Discovery 1.0 Section 3 |
| `claims_locales_supported` | OPTIONAL | Claims 值支持的语言标签列表 | OpenID Connect Discovery 1.0 Section 3 |
| `ui_locales_supported` | OPTIONAL | UI 支持的语言标签列表 | OpenID Connect Discovery 1.0 Section 3 |
| `claims_parameter_supported` | OPTIONAL | 是否支持 `claims` 参数；省略默认 `false` | OpenID Connect Discovery 1.0 Section 3 |
| `request_parameter_supported` | OPTIONAL | 是否支持 `request` 参数；省略默认 `false` | OpenID Connect Discovery 1.0 Section 3 |
| `request_uri_parameter_supported` | OPTIONAL | 是否支持 `request_uri` 参数；省略默认 `true` | OpenID Connect Discovery 1.0 Section 3 |
| `require_request_uri_registration` | OPTIONAL | 是否要求预注册 `request_uri`；省略默认 `false` | OpenID Connect Discovery 1.0 Section 3 |
| `op_policy_uri` | OPTIONAL | OP policy URL | OpenID Connect Discovery 1.0 Section 3 |
| `op_tos_uri` | OPTIONAL | OP terms of service URL | OpenID Connect Discovery 1.0 Section 3 |
| `code_challenge_methods_supported` | OPTIONAL | 支持的 PKCE code challenge method，如 `S256` | RFC 8414 Section 2 |

### 15.2 Authorization Endpoint

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `GET` 或 `POST` | `{authorization_endpoint}` | URL 来自 Discovery 响应字段 `authorization_endpoint`；标准不要求固定路径名 | OpenID Connect Discovery 1.0 Section 3；OpenID Connect Core 1.0 Section 3.1.2 |

请求参数（OIDC 授权码流程）：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `scope` | REQUIRED | OIDC 请求必须包含 `openid`；其他 scope 可存在 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `response_type` | REQUIRED | 授权码流程为 `code` | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `client_id` | REQUIRED | 客户端标识 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `redirect_uri` | REQUIRED | 回调 URI；必须与预注册值精确匹配 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `state` | RECOMMENDED | 回调时维护状态，常用于 CSRF 防护 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `response_mode` | OPTIONAL | 指定授权端点返回参数的方式；请求默认方式时不推荐使用 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `nonce` | OPTIONAL（授权码流程） | 绑定客户端会话与 ID Token，防重放；Implicit Flow 中 REQUIRED | OpenID Connect Core 1.0 Section 3.1.2.1、Section 3.2.2.1 |
| `display` | OPTIONAL | 指定认证/授权 UI 展示方式 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `prompt` | OPTIONAL | 指定是否提示重新登录、同意或选择账号 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `max_age` | OPTIONAL | 允许的最大认证时间；使用时返回的 ID Token 必须包含 `auth_time` | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `ui_locales` | OPTIONAL | UI 语言偏好 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `id_token_hint` | OPTIONAL | 传入之前签发的 ID Token，提示当前/过去的用户会话 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `login_hint` | OPTIONAL | 登录标识提示 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `acr_values` | OPTIONAL | 请求的认证上下文级别列表 | OpenID Connect Core 1.0 Section 3.1.2.1 |
| `claims` | OPTIONAL | 请求特定 Claims | OpenID Connect Core 1.0 Section 5.5 |
| `request` | OPTIONAL | Request Object JWT | OpenID Connect Core 1.0 Section 6.1 |
| `request_uri` | OPTIONAL | 指向 Request Object 的 URI | OpenID Connect Core 1.0 Section 6.2 |
| `code_challenge` | PKCE 使用时 REQUIRED | PKCE code challenge | RFC 7636 Section 4.3 |
| `code_challenge_method` | OPTIONAL | PKCE challenge 方法；省略默认 `plain`，推荐 `S256` | RFC 7636 Section 4.3 |

成功响应参数（授权码流程，重定向到 `redirect_uri`）：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `code` | REQUIRED | Authorization Code | RFC 6749 Section 4.1.2 |
| `state` | 条件 REQUIRED | 如果请求包含 `state`，响应必须原样带回 | RFC 6749 Section 4.1.2 |

错误响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `error` | REQUIRED | 错误码 | OpenID Connect Core 1.0 Section 3.1.2.6；RFC 6749 Section 4.1.2.1 |
| `error_description` | OPTIONAL | 人类可读错误说明 | OpenID Connect Core 1.0 Section 3.1.2.6；RFC 6749 Section 4.1.2.1 |
| `error_uri` | OPTIONAL | 错误说明页面 URI | OpenID Connect Core 1.0 Section 3.1.2.6；RFC 6749 Section 4.1.2.1 |
| `state` | 条件 REQUIRED | 如果请求包含 `state`，错误响应必须带回 | OpenID Connect Core 1.0 Section 3.1.2.6；RFC 6749 Section 4.1.2.1 |

没有统一标准的部分：

| 项目 | 结论 | 原因 |
| --- | --- | --- |
| 用户名/密码登录表单字段 | 无 OAuth2/OIDC 统一参数 | OIDC 只规定 Authorization Endpoint 负责认证最终用户；具体登录页面、MFA、扫码、密码字段、会话 Cookie 都是 OP 实现细节 |
| 用户同意页面字段 | 无 OAuth2/OIDC 统一参数 | 标准要求 OP 获取授权决定，但不规定 UI 表单结构 |

### 15.3 Token Endpoint：authorization_code

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `POST` | `{token_endpoint}` | URL 来自 Discovery 响应字段 `token_endpoint`；请求体使用 `application/x-www-form-urlencoded` | OpenID Connect Discovery 1.0 Section 3；RFC 6749 Section 3.2 |

请求参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `grant_type` | REQUIRED | 值必须为 `authorization_code` | RFC 6749 Section 4.1.3 |
| `code` | REQUIRED | Authorization Endpoint 返回的 code | RFC 6749 Section 4.1.3 |
| `redirect_uri` | 条件 REQUIRED | 授权请求中包含 `redirect_uri` 时必需，且值必须一致；OIDC 授权码流程中请求端已要求 `redirect_uri` | RFC 6749 Section 4.1.3；OpenID Connect Core 1.0 Section 3.1.3.2 |
| `client_id` | 条件 REQUIRED | 未进行客户端认证时需要；Confidential Client 必须按注册方式认证 | RFC 6749 Section 4.1.3；OpenID Connect Core 1.0 Section 3.1.3.1 |
| `code_verifier` | PKCE 使用时 REQUIRED | PKCE verifier | RFC 7636 Section 4.5 |

客户端认证：

| 位置 | 参数/机制 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| Header | `Authorization: Basic base64(client_id:client_secret)` | Confidential Client 通常必需，取决于注册的认证方式 | `client_secret_basic` | RFC 6749 Section 2.3.1；OpenID Connect Core 1.0 Section 9 |
| Body | `client_id`、`client_secret` | 支持 `client_secret_post` 时使用 | 不推荐作为唯一方式，具体取决于注册和 OP 支持 | RFC 6749 Section 2.3.1；OpenID Connect Core 1.0 Section 9 |

成功响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `access_token` | REQUIRED | 授权服务器签发的 access token | RFC 6749 Section 5.1 |
| `token_type` | REQUIRED | Token 类型；OIDC Bearer 场景为 `Bearer`，除非另有协商 | RFC 6749 Section 5.1；OpenID Connect Core 1.0 Section 3.1.3.3 |
| `expires_in` | RECOMMENDED | access token 有效期，秒 | RFC 6749 Section 5.1 |
| `refresh_token` | OPTIONAL | 用于刷新 access token | RFC 6749 Section 5.1 |
| `scope` | 条件 REQUIRED | 如果与请求 scope 不一致则必需；相同则 OPTIONAL | RFC 6749 Section 5.1 |
| `id_token` | OIDC 授权码流程 REQUIRED | 认证会话对应的 ID Token | OpenID Connect Core 1.0 Section 3.1.3.3 |

错误响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `error` | REQUIRED | 错误码，如 `invalid_request`、`invalid_client`、`invalid_grant` | RFC 6749 Section 5.2 |
| `error_description` | OPTIONAL | 人类可读错误说明 | RFC 6749 Section 5.2 |
| `error_uri` | OPTIONAL | 错误说明页面 URI | RFC 6749 Section 5.2 |

### 15.4 Token Endpoint：refresh_token

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `POST` | `{token_endpoint}` | 与 authorization code 换 token 使用同一个 Token Endpoint | RFC 6749 Section 6；RFC 6749 Section 3.2 |

请求参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `grant_type` | REQUIRED | 值必须为 `refresh_token` | RFC 6749 Section 6 |
| `refresh_token` | REQUIRED | 客户端之前获得的 refresh token | RFC 6749 Section 6 |
| `scope` | OPTIONAL | 请求的 scope；不得包含原授权未授予的 scope | RFC 6749 Section 6 |

响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `access_token` | REQUIRED | 新 access token | RFC 6749 Section 5.1、Section 6 |
| `token_type` | REQUIRED | Token 类型 | RFC 6749 Section 5.1 |
| `expires_in` | RECOMMENDED | access token 有效期，秒 | RFC 6749 Section 5.1 |
| `refresh_token` | OPTIONAL | 可返回新的 refresh token | RFC 6749 Section 5.1、Section 6 |
| `scope` | 条件 REQUIRED | 如果与请求 scope 不一致则必需；相同则 OPTIONAL | RFC 6749 Section 5.1 |

### 15.5 ID Token Claims

ID Token 不是单独 HTTP 接口，而是 Token Endpoint 响应中的 `id_token` 参数。它是 JWT，下面是 OpenID Connect Core 对 ID Token Claims 的标准要求。

| Claim | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `iss` | REQUIRED | Issuer Identifier | OpenID Connect Core 1.0 Section 2 |
| `sub` | REQUIRED | Subject Identifier；同一 issuer 下本地唯一且不复用 | OpenID Connect Core 1.0 Section 2 |
| `aud` | REQUIRED | Audience，必须包含 RP 的 `client_id` | OpenID Connect Core 1.0 Section 2 |
| `exp` | REQUIRED | 过期时间 | OpenID Connect Core 1.0 Section 2 |
| `iat` | REQUIRED | 签发时间 | OpenID Connect Core 1.0 Section 2 |
| `auth_time` | 条件 REQUIRED | 使用 `max_age` 请求时必须返回；其他场景 OPTIONAL | OpenID Connect Core 1.0 Section 2、Section 3.1.2.1 |
| `nonce` | 条件 REQUIRED | 请求中含 `nonce` 时应返回并校验；Implicit Flow 中 REQUIRED | OpenID Connect Core 1.0 Section 2、Section 3.2.2.1 |
| `acr` | OPTIONAL | Authentication Context Class Reference | OpenID Connect Core 1.0 Section 2 |
| `amr` | OPTIONAL | Authentication Methods References | OpenID Connect Core 1.0 Section 2 |
| `azp` | OPTIONAL / 条件相关 | Authorized party；存在时必须包含被签发方的 OAuth2 Client ID | OpenID Connect Core 1.0 Section 2 |

### 15.6 UserInfo Endpoint

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `GET` 或 `POST` | `{userinfo_endpoint}` | URL 来自 Discovery 响应字段 `userinfo_endpoint`；OIDC 要求支持 `GET` 和 `POST` | OpenID Connect Discovery 1.0 Section 3；OpenID Connect Core 1.0 Section 5.3 |

请求参数：

| 位置 | 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| Header | `Authorization: Bearer <access_token>` | 推荐方式；access token 必须发送 | UserInfo 请求必须携带通过 OIDC 获得的 access token；推荐 GET + Authorization header | OpenID Connect Core 1.0 Section 5.3.1；RFC 6750 Section 2.1 |
| Body | `access_token` | RFC 6750 支持但不推荐 | 仅在满足 RFC 6750 条件时可用 | RFC 6750 Section 2.2 |
| Query | `access_token` | RFC 6750 支持但不推荐 | 因 URL 记录风险，不推荐 | RFC 6750 Section 2.3 |

成功响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `sub` | REQUIRED | UserInfo Response 必须始终返回；客户端必须验证它与 ID Token 的 `sub` 一致 | OpenID Connect Core 1.0 Section 5.3.2 |
| 其他 Standard Claims | OPTIONAL | 如 `name`、`preferred_username`、`email`、`email_verified` 等；OP 可因隐私原因不返回某些请求的 claims | OpenID Connect Core 1.0 Section 5.1、Section 5.3.2 |

错误响应参数：

| 位置 | 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| Header | `WWW-Authenticate` | 认证缺失或无效时 REQUIRED | Bearer challenge | RFC 6750 Section 3；OpenID Connect Core 1.0 Section 5.3.3 |
| Header auth-param | `realm` | OPTIONAL | 保护域 | RFC 6750 Section 3 |
| Header auth-param | `scope` | OPTIONAL | 所需 scope | RFC 6750 Section 3 |
| Header auth-param | `error` | 认证失败时 SHOULD | `invalid_request`、`invalid_token`、`insufficient_scope` | RFC 6750 Section 3、Section 3.1 |
| Header auth-param | `error_description` | OPTIONAL | 人类可读错误说明 | RFC 6750 Section 3 |
| Header auth-param | `error_uri` | OPTIONAL | 错误说明 URI | RFC 6750 Section 3 |

### 15.7 JWKS Endpoint

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `GET` | `{jwks_uri}` | URL 来自 Discovery 响应字段 `jwks_uri`；返回 JWK Set | OpenID Connect Discovery 1.0 Section 3；RFC 7517 Section 5 |

请求参数：

| 位置 | 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| Path | `jwks_uri` 指向的 URL | REQUIRED by Discovery | 规范定义返回 JWK Set；没有 query/body 参数 | OpenID Connect Discovery 1.0 Section 3；RFC 7517 Section 5 |

响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `keys` | REQUIRED | JWK Set 的成员，值是 JWK 数组 | RFC 7517 Section 5 |

JWK 对象常见参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `kty` | REQUIRED | Key Type | RFC 7517 Section 4.1 |
| `use` | OPTIONAL，除非应用要求 | 公钥用途，如 `sig`、`enc` | RFC 7517 Section 4.2 |
| `key_ops` | OPTIONAL | 密钥操作列表 | RFC 7517 Section 4.3 |
| `alg` | OPTIONAL | 该 key 预期使用的算法 | RFC 7517 Section 4.4 |
| `kid` | OPTIONAL | Key ID | RFC 7517 Section 4.5 |
| `x5u` | OPTIONAL | X.509 URL | RFC 7517 Section 4.6 |
| `x5c` | OPTIONAL | X.509 certificate chain | RFC 7517 Section 4.7 |
| `x5t` | OPTIONAL | X.509 certificate SHA-1 thumbprint | RFC 7517 Section 4.8 |
| `x5t#S256` | OPTIONAL | X.509 certificate SHA-256 thumbprint | RFC 7517 Section 4.9 |

没有统一到单一表里的部分：

| 项目 | 结论 | 原因 |
| --- | --- | --- |
| RSA 的 `n`、`e`，EC 的 `crv`、`x`、`y` 等 | 由具体 key type 规范定义 | RFC 7517 规定 JWK/JWK Set 通用结构；key-type-specific 参数在 JWA 等规范中定义 |
| JWKS 响应里暴露私钥或对称密钥 | OIDC Discovery 明确不应包含 | OpenID Connect Discovery 1.0 Section 3 规定 JWK Set 不得包含 private 或 symmetric key values |

### 15.8 资源服务接口

OAuth2 不规定你的业务资源路径、请求参数和成功响应 JSON。它只规定 access token 的使用方式和错误响应格式。

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| 由业务 API 定义 | 由资源服务器定义，例如 `/api/profile` | OAuth2/RFC6750 不规定资源接口 URL、HTTP 方法或成功响应 schema | RFC 6749 Section 7；RFC 6750 |

请求参数：

| 位置 | 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| Header | `Authorization: Bearer <access_token>` | 推荐方式 | Bearer token 的标准传递方式 | RFC 6750 Section 2.1 |
| Body | `access_token` | MAY，但有严格条件且不推荐 | 必须是 `application/x-www-form-urlencoded`，且 GET 不可用 | RFC 6750 Section 2.2 |
| Query | `access_token` | MAY，但不推荐 | 有日志泄露风险，仅作为兼容方式 | RFC 6750 Section 2.3 |
| 业务参数 | 无统一标准 | 由资源服务 API 自己定义 | RFC 6749 Section 7 只定义访问受保护资源使用 access token，不定义业务 API schema |

成功响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| 业务 JSON | 无统一标准 | OAuth2/RFC6750 不定义资源服务器成功响应体；由业务 API 自己定义 | RFC 6749 Section 7；RFC 6750 |

错误响应参数同 UserInfo 的 Bearer 错误响应：`WWW-Authenticate` header 必须用于认证缺失/无效场景；`error` 可为 `invalid_request`、`invalid_token`、`insufficient_scope`。

### 15.9 Token Introspection Endpoint

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `POST` | `{introspection_endpoint}` 或授权服务器文档声明的 introspection URL | RFC 7662 定义 introspection endpoint 的请求/响应；RFC 8414 定义可通过元数据字段 `introspection_endpoint` 发布 | RFC 7662 Section 2；RFC 8414 Section 2 |

请求参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `token` | REQUIRED | 要 introspect 的 token 字符串 | RFC 7662 Section 2.1 |
| `token_type_hint` | OPTIONAL | token 类型提示，如 `access_token`、`refresh_token`；服务端可忽略 | RFC 7662 Section 2.1；RFC 7009 Section 4.1.2 |
| 其他上下文参数 | OPTIONAL / 扩展 | 规范允许额外可选参数，但定义超出 RFC 7662 范围，应由服务文档或扩展定义 | RFC 7662 Section 2.1 |

响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `active` | REQUIRED | token 当前是否 active | RFC 7662 Section 2.2 |
| `scope` | OPTIONAL | token 关联的 scope 字符串 | RFC 7662 Section 2.2 |
| `client_id` | OPTIONAL | 请求 token 的 OAuth2 client id | RFC 7662 Section 2.2 |
| `username` | OPTIONAL | 资源拥有者的人类可读标识 | RFC 7662 Section 2.2 |
| `token_type` | OPTIONAL | token 类型 | RFC 7662 Section 2.2 |
| `exp` | OPTIONAL | 过期时间戳 | RFC 7662 Section 2.2 |
| `iat` | OPTIONAL | 签发时间戳 | RFC 7662 Section 2.2 |
| `nbf` | OPTIONAL | 生效前不可用时间戳 | RFC 7662 Section 2.2 |
| `sub` | OPTIONAL | Subject | RFC 7662 Section 2.2 |
| `aud` | OPTIONAL | Audience | RFC 7662 Section 2.2 |
| `iss` | OPTIONAL | Issuer | RFC 7662 Section 2.2 |
| `jti` | OPTIONAL | JWT ID | RFC 7662 Section 2.2 |
| 扩展字段 | OPTIONAL / 扩展 | 服务特定字段可以扩展；跨域使用的字段应注册 | RFC 7662 Section 2.2、Section 3.1 |

错误响应参数：鉴权失败等错误按 OAuth2 Token Error Response 或 HTTP 状态处理，RFC 7662 Section 2.3 指向相应错误响应规则。

### 15.10 Token Revocation Endpoint

URL 与方法：

| 方法 | URL | 说明 | 来源 |
| --- | --- | --- | --- |
| `POST` | `{revocation_endpoint}` 或授权服务器文档声明的 revocation URL | RFC 7009 定义 revocation endpoint 的请求/响应；RFC 8414 定义可通过元数据字段 `revocation_endpoint` 发布 | RFC 7009 Section 2；RFC 8414 Section 2 |

请求参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `token` | REQUIRED | 客户端希望撤销的 token | RFC 7009 Section 2.1 |
| `token_type_hint` | OPTIONAL | token 类型提示；初始注册值包括 `access_token`、`refresh_token` | RFC 7009 Section 2.1、Section 4.1.2.2 |

响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| 无标准响应体参数 | 不适用 | token 成功撤销或 token 无效时都返回 HTTP 200；响应体内容被客户端忽略 | RFC 7009 Section 2.2 |

错误响应参数：

| 参数 | 必需性 | 说明 | 来源 |
| --- | --- | --- | --- |
| `error` | REQUIRED（错误时） | OAuth2 错误码；Revocation 额外定义 `unsupported_token_type` | RFC 7009 Section 2.2.1；RFC 6749 Section 5.2 |
| `error_description` | OPTIONAL | 人类可读错误说明 | RFC 6749 Section 5.2 |
| `error_uri` | OPTIONAL | 错误说明 URI | RFC 6749 Section 5.2 |

## 16. Gitea 接入建议

Gitea 作为 `openidConnect` 客户端时，一般配置：

```bash
gitea admin auth add-oauth \
  --name "oidc" \
  --provider openidConnect \
  --key "client_id" \
  --secret "client_secret" \
  --auto-discover-url "https://auth.example.com/.well-known/openid-configuration" \
  --scopes "openid,profile,email"
```

服务端至少应保证：

| 要求 | 说明 |
| --- | --- |
| `redirect_uri` 精确匹配 | Gitea 的回调通常形如 `/user/oauth2/{name}/callback` |
| `scope` 支持 `openid` | OIDC 必需 |
| 返回稳定 `sub` | 用于绑定 Gitea 用户 |
| 返回可用 `email` | Gitea 通常需要邮箱创建或匹配用户 |
| `id_token` 可验证 | 推荐 RS256/ES256，并通过 JWKS 暴露公钥 |
| `issuer` 一致 | Discovery、ID Token、服务配置里的 issuer 必须一致 |

来源：Gitea 认证源命令参数见 Gitea Command Line 文档；Gitea OAuth2/OIDC 端点和支持授权类型见 Gitea OAuth2 Provider 文档。

## 17. 来源

- RFC 6749: The OAuth 2.0 Authorization Framework: https://www.rfc-editor.org/rfc/rfc6749.html
- RFC 6750: The OAuth 2.0 Authorization Framework: Bearer Token Usage: https://www.rfc-editor.org/rfc/rfc6750.html
- RFC 7517: JSON Web Key (JWK): https://www.rfc-editor.org/rfc/rfc7517.html
- RFC 7519: JSON Web Token (JWT): https://www.rfc-editor.org/rfc/rfc7519.html
- RFC 7636: Proof Key for Code Exchange by OAuth Public Clients: https://www.rfc-editor.org/rfc/rfc7636.html
- RFC 7662: OAuth 2.0 Token Introspection: https://www.rfc-editor.org/rfc/rfc7662.html
- RFC 7009: OAuth 2.0 Token Revocation: https://www.rfc-editor.org/rfc/rfc7009.html
- RFC 8414: OAuth 2.0 Authorization Server Metadata: https://www.rfc-editor.org/rfc/rfc8414.html
- OpenID Connect Core 1.0: https://openid.net/specs/openid-connect-core-1_0.html
- OpenID Connect Discovery 1.0: https://openid.net/specs/openid-connect-discovery-1_0.html
- Gitea Authentication 文档: https://docs.gitea.com/usage/authentication
- Gitea OAuth2 Provider 文档: https://docs.gitea.com/1.24/development/oauth2-provider
- Gitea Command Line 文档: https://docs.gitea.com/usage/command-line
