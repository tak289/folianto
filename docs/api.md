# API reference

All functions of Folianto are available under `/api/v1`. Every installation also serves this
reference itself at `/api/docs`, and the schema at `/api/openapi.json`.

Authentication: the web interface uses a session cookie (`POST /api/v1/session`); scripts and
agents send a personal access token or an OAuth access token as `Authorization: Bearer …`
(read-only).

<swagger-ui src="openapi.json"/>
