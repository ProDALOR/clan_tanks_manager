//! Public wire formats for dynamic JSON and the embedded API explorer.
use super::*;
use axum::{
    extract::Request,
    middleware::{Next, map_response},
    response::Response,
};
use utoipa::{
    ToSchema,
    openapi::{
        OpenApi, Server,
        security::{Http, HttpAuthScheme, SecurityScheme},
    },
};
use utoipa_swagger_ui::{Config, SwaggerUi};

impl axum::extract::FromRequestParts<Shared> for Access {
    type Rejection = Code;
    async fn from_request_parts(
        parts: &mut axum::http::request::Parts,
        app: &Shared,
    ) -> Result<Self, Code> {
        app.authorize(&parts.headers)
    }
}

#[derive(ToSchema, Serialize)]
pub struct Error {
    status: u16,
    error: String,
}

pub async fn errors(req: Request, next: Next) -> Response {
    let mut res = next.run(req).await;
    let code = res.status();
    if code.is_client_error() || code.is_server_error() {
        let h = res.headers_mut();
        h.remove("content-length");
        h.remove("content-encoding");
        h.insert("content-type", "application/json".parse().unwrap());
        h.insert("cache-control", "no-store".parse().unwrap());
        if code == Code::UNAUTHORIZED {
            h.insert("www-authenticate", "Bearer".parse().unwrap());
        }
        *res.body_mut() = Json(Error {
            status: code.as_u16(),
            error: code.canonical_reason().unwrap_or("Error").into(),
        })
        .into_response()
        .into_body();
    }
    res
}

pub fn docs(mut spec: OpenApi) -> Router<Shared> {
    spec.info.version = env!("CARGO_PKG_VERSION").into();
    spec.info.title = "Clan Tanks Manager".into();
    spec.info.description=Some("Открытые данные сайта и протокол мода. Время в миллисекундах Unix. Публичный id игрока отличается от номера аккаунта в моде. Для записи через /v1 нужен токен мода. Запросы изменяют реальные данные сервера.".into());
    spec.servers = Some(vec![Server::new("../")]);
    spec.components
        .get_or_insert_with(Default::default)
        .add_security_scheme(
            "modToken",
            SecurityScheme::Http(Http::new(HttpAuthScheme::Bearer)),
        );
    let ui = SwaggerUi::new("/swagger-ui")
        .url("/api/openapi.json", spec)
        .config(Config::new(["../api/openapi.json"]));
    // Preserve the external nginx prefix when normalizing the trailing slash.
    Router::from(ui).layer(map_response(|mut res: Response| async move {
        if res.status().is_redirection() {
            res.headers_mut()
                .insert("location", "swagger-ui/".parse().unwrap());
        }
        res
    }))
}

#[derive(Deserialize, utoipa::IntoParams)]
#[into_params(parameter_in=Query)]
pub struct ClanQuery {
    pub clan: Option<String>,
}
#[derive(Deserialize, utoipa::IntoParams)]
#[into_params(parameter_in=Query)]
pub struct StreamQuery {
    pub clan: Option<String>,
    /// 1 — отправлять изменения после первого снимка.
    pub delta: Option<String>,
}
#[derive(Deserialize, utoipa::IntoParams)]
#[into_params(parameter_in=Query)]
pub struct PlayersQuery {
    /// Тег клана. Пустая строка выбирает игроков без клана.
    pub clan: Option<String>,
    /// 1 — все игроки, если clan отсутствует.
    pub all: Option<String>,
    /// 1 — включить гостей общих команд.
    pub teams: Option<String>,
    /// Точный ник для полной комплектации.
    pub name: Option<String>,
    /// Ревизия предыдущего ответа.
    pub since: Option<u64>,
    /// До 80 публичных id через запятую для принудительного обновления.
    pub include: Option<String>,
    /// 1 — вернуть отдельные метаданные неизменившихся ангаров.
    pub meta: Option<String>,
    /// 1 — только список участников.
    pub roster: Option<String>,
}
#[derive(Deserialize, utoipa::IntoParams)]
#[into_params(parameter_in=Query)]
pub struct ProgressQuery {
    pub clan: String,
    /// Идентификатор события. По умолчанию последнее доступное.
    pub event: Option<String>,
    /// Ревизия выбранного события.
    pub since: Option<String>,
}

#[allow(dead_code)]
mod models {
    use super::*;
    use std::collections::BTreeMap;
    #[derive(ToSchema)]
    pub struct Clan {
        tag: String,
        count: u64,
    }
    #[derive(ToSchema)]
    pub struct Tank {
        cd: u64,
        name: String,
        level: u8,
        elite: bool,
        progress: Option<u8>,
        r#type: String,
        body: String,
        crew: String,
        state: String,
        art: Option<String>,
        details: Option<V>,
    }
    #[derive(ToSchema)]
    pub struct Player {
        id: String,
        name: String,
        clan: String,
        at: u64,
        tanks: Vec<V>,
        rooms: Vec<RoomKey>,
        timing: Option<V>,
        version: Option<String>,
    }
    #[derive(ToSchema)]
    pub struct Players {
        players: Vec<Player>,
        meta: BTreeMap<String, V>,
        ids: Vec<String>,
        revision: u64,
        now: u64,
    }
    #[derive(ToSchema)]
    pub struct History {
        at: u64,
        count: u64,
        skipped: u64,
    }
    #[derive(ToSchema)]
    pub struct Room {
        kind: String,
        id: String,
        members: Vec<String>,
        roster: BTreeMap<String, V>,
    }
    #[derive(ToSchema)]
    pub struct Presence {
        revision: u64,
        rooms: Vec<Room>,
        players: BTreeMap<String, V>,
        ids: Vec<String>,
        now: u64,
    }
    #[derive(ToSchema)]
    pub struct EventInfo {
        id: String,
        title: String,
        season: String,
        dates: String,
        revision: String,
    }
    #[derive(ToSchema)]
    pub struct Score {
        name: String,
        at: u64,
        locked: bool,
        tasks: Vec<progress::Task>,
        level: Option<progress::Level>,
    }
    #[derive(ToSchema)]
    pub struct Events {
        events: Vec<EventInfo>,
        event: Option<EventInfo>,
        scores: Option<BTreeMap<String, Score>>,
        unchanged: Option<bool>,
    }
    #[derive(ToSchema)]
    pub struct ModInfo {
        version: String,
        game: String,
        site: String,
        available: bool,
        sync: bool,
    }
    #[derive(ToSchema)]
    pub struct ModConfig {
        url: String,
        #[schema(format=Password)]
        key: String,
        enabled: bool,
        #[schema(rename = "publishHangar")]
        publish_hangar: bool,
    }
    #[derive(ToSchema)]
    pub struct Saved {
        ok: bool,
    }
    #[derive(ToSchema)]
    pub struct Uploaded {
        count: Option<u64>,
        base: Option<u64>,
    }
    #[derive(ToSchema)]
    pub struct Card {
        cd: u64,
        body: String,
        ready: Option<bool>,
        setup: Option<V>,
        roster: Option<Vec<V>>,
        unselected: Option<bool>,
        candidate: Option<u64>,
        excluded: Option<bool>,
        #[schema(rename = "checkHangar")]
        check_hangar: Option<bool>,
        rules: Option<V>,
    }
}
pub use models::*;

#[derive(Deserialize, utoipa::IntoParams)]
#[into_params(parameter_in=Query)]
pub struct LoadoutQuery {
    /// До 48 пар публичный_id:код_машины через запятую.
    pub items: String,
}

#[derive(Serialize, ToSchema)]
pub struct PreviewItem {
    pub name: String,
    pub icon: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub variant: Option<String>,
}
#[derive(Serialize, ToSchema)]
#[serde(rename_all = "camelCase")]
pub struct LoadoutPreview {
    pub id: String,
    pub cd: u64,
    pub opt_devices: Option<Vec<PreviewItem>>,
    pub consumables: Option<Vec<PreviewItem>>,
}
