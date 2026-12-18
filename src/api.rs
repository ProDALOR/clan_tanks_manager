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
    /// Версии разделов для облегчённого ответа моду. «0» для первого запроса.
    pub since: Option<String>,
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
    /// Публичные ID участников команды через запятую, до 128.
    pub players: Option<String>,
    pub clan: String,
    /// Идентификатор события. По умолчанию последнее доступное.
    pub event: Option<String>,
    /// Ревизия выбранного события.
    pub since: Option<String>,
}

#[derive(Clone, Serialize, Deserialize, ToSchema)]
pub struct Vehicle {
    pub cd: u64,
    pub name: String,
    pub level: u8,
    pub r#type: String,
    pub state: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub art: Option<String>,
}
#[derive(Clone, Serialize, Deserialize, ToSchema)]
pub struct Summary {
    /// Заполнено слотов оборудования и снаряжения (0–6).
    #[serde(skip_deserializing, skip_serializing_if = "Option::is_none")]
    pub filled: Option<u8>,
    #[serde(flatten)]
    pub vehicle: Vehicle,
    pub crew: String,
}
#[derive(Clone, Serialize, Deserialize, ToSchema)]
pub struct Tank {
    #[serde(skip)]
    pub kit: std::sync::OnceLock<String>,
    #[serde(flatten)]
    pub summary: Summary,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub details: Option<Details>,
}
#[derive(Serialize, ToSchema)]
pub struct RosterVehicle {
    /// Версия комплектации и экипажа машины.
    pub kit: String,
    #[serde(flatten)]
    pub vehicle: Vehicle,
    /// Число занятых слотов оборудования и снаряжения (0–6). Пропущено при неполных данных.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub filled: Option<u8>,
}
#[derive(Serialize, ToSchema)]
pub struct Vehicles {
    pub revision: String,
    pub tanks: Vec<RosterVehicle>,
    pub age: u64,
    pub restricted: bool,
}

#[derive(Serialize, ToSchema)]
#[serde(untagged)]
pub enum TankList {
    Brief(Vec<Summary>),
    Full(Vec<Tank>),
}
#[derive(Serialize, ToSchema)]
pub struct Selection {
    #[serde(flatten)]
    pub room: RoomKey,
    pub cd: u64,
}
#[derive(Default, Serialize, Deserialize, ToSchema, Clone)]
pub struct Timing {
    pub start: Option<u64>,
    pub finish: Option<u64>,
    pub skipped: Option<u64>,
}
#[derive(Serialize, ToSchema)]
pub struct Meta {
    pub at: u64,
    pub timing: Timing,
}

#[derive(Serialize, ToSchema)]
pub struct Player {
    /// Версия содержимого ангара, сохраняется при проверках без изменений.
    pub content: u64,
    pub id: String,
    pub name: String,
    pub clan: String,
    pub at: u64,
    pub tanks: TankList,
    pub rooms: Vec<Selection>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub timing: Option<Timing>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub version: Option<String>,
}
#[derive(Serialize, ToSchema)]
pub struct Players {
    pub players: Vec<Player>,
    pub meta: Map<String, Meta>,
    pub ids: Vec<String>,
    pub revision: u64,
    pub now: u64,
}
#[derive(Serialize, ToSchema)]
pub struct Directory {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub columns: Option<progress::Columns>,
    pub revision: u64,
    pub cursor: String,
    /// Изменившиеся игроки события с прошлого запроса. Пустой массив означает перепроверку видимых строк.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub progress: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ids: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub rooms: Option<Vec<Room>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub players: Option<Map<String, DirectoryPlayer>>,
}
#[derive(Clone, Serialize, ToSchema)]
pub struct DirectoryPlayer {
    pub room: Option<RoomKey>,
    pub cd: u64,
    pub rules: Option<RoomRules>,
}
#[derive(Serialize, ToSchema)]
#[serde(untagged)]
pub enum PresenceResult {
    Full(Presence),
    Compact(Directory),
}
#[derive(Clone, Debug, Default, PartialEq, Deserialize, Serialize, ToSchema)]
#[serde(rename_all = "camelCase")]
pub struct Description {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub map: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub side: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub opponent: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    /// Время начала боя в секундах Unix.
    pub start_time: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub level: Option<u8>,
}

#[derive(Clone, Serialize, ToSchema)]
pub struct Room {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub description: Option<Description>,
    pub kind: String,
    pub id: String,
    pub members: Vec<String>,
    pub roster: Map<String, Member>,
}
#[derive(Serialize, ToSchema)]
pub struct Presence {
    pub columns: progress::Columns,
    pub progress: Map<String, u64>,
    pub events: u64,
    pub revision: u64,
    pub rooms: Vec<Room>,
    pub players: Map<String, Status>,
    pub ids: Vec<String>,
    pub now: u64,
}
#[derive(Serialize, Clone, ToSchema)]
pub struct EventInfo {
    #[serde(skip)]
    pub season_code: String,
    pub id: String,
    pub title: String,
    pub season: String,
    pub dates: String,
    pub revision: String,
}
#[derive(Clone, Serialize, Deserialize, ToSchema)]
pub struct Score {
    pub name: String,
    #[serde(default)]
    pub at: u64,
    pub locked: bool,
    pub metrics: Vec<progress::Metric>,
}
#[derive(Clone, Serialize, ToSchema)]
pub struct EventStatus {
    pub season: String,
    pub dates: String,
    pub title: String,
    pub score: Score,
}
#[derive(Serialize, Default, ToSchema)]
pub struct Events {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub columns: Option<progress::Columns>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub team: Option<Map<String, EventStatus>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ids: Option<Vec<String>>,
    pub events: Vec<EventInfo>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub event: Option<EventInfo>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub scores: Option<Map<String, Score>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub unchanged: Option<bool>,
}
#[derive(Serialize, ToSchema)]
pub struct ModInfo {
    pub version: String,
    pub site: String,
    pub available: bool,
    pub sync: bool,
}
#[derive(Serialize, ToSchema)]
pub struct ModConfig {
    pub url: String,
    #[schema(format=Password)]
    pub key: String,
    pub enabled: bool,
    #[serde(rename = "publishHangar")]
    pub publish_hangar: bool,
}
#[derive(Serialize, ToSchema)]
pub struct Saved {
    pub ok: bool,
}
#[derive(Serialize, Default, ToSchema)]
pub struct Uploaded {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub count: Option<usize>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub base: Option<u64>,
}
#[derive(Deserialize, ToSchema)]
#[serde(rename_all = "camelCase")]
pub struct Card {
    /// Номер полного описания. При повторе достаточно номера без полей.
    pub description_version: Option<u64>,
    pub description: Option<Description>,
    pub cd: u64,
    pub body: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub crew: Option<Vec<CrewMember>>,
    pub ready: Option<bool>,
    #[serde(default)]
    pub setup: Option<Setup>,
    pub roster: Option<Vec<MemberReport>>,
    pub unselected: Option<bool>,
    pub candidate: Option<u64>,
    pub excluded: Option<bool>,
    pub check_hangar: Option<bool>,
    pub rules: Option<RoomRules>,
}

// A missing field must never be treated as an explicit null (delete or leave).
pub fn required_nullable<'de, D: serde::Deserializer<'de>, T: Deserialize<'de>>(
    d: D,
) -> Result<Option<T>, D::Error> {
    Option::<T>::deserialize(d)
}

#[derive(Serialize, ToSchema, Default)]
pub struct PlayerCard {
    pub cd: u64,
    pub body: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub crew: Option<Vec<CrewMember>>,
    pub age: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ready: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub setup: Option<Setup>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub excluded: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub snapshot: Option<bool>,
}
#[derive(Serialize, ToSchema, Default)]
pub struct SyncResult {
    #[serde(rename = "_needDescription", skip_serializing_if = "Option::is_none")]
    pub need_description: Option<bool>,
    #[serde(rename = "_needHangar", skip_serializing_if = "Option::is_none")]
    pub need_hangar: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub closed: Option<bool>,
    /// Карточки по номерам аккаунтов
    #[serde(flatten)]
    pub cards: Map<String, PlayerCard>,
}
#[derive(Serialize, ToSchema, PartialEq)]
pub struct Status {
    pub at: u64,
    pub cd: u64,
    pub room: Option<RoomKey>,
    pub ready: Option<bool>,
    pub setup: Option<Setup>,
    pub rules: Option<RoomRules>,
    pub excluded: bool,
    pub unselected: bool,
    pub candidate: Option<u64>,
    pub indirect: bool,
}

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
    pub battle_boosters: Option<Vec<PreviewItem>>,
}

#[derive(Default, Serialize, Deserialize, ToSchema, PartialEq, Clone, Hash)]
#[serde(rename_all = "camelCase")]
pub struct Setup {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub opt_devices: Option<Vec<Slot>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub shells: Option<Vec<Slot>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub consumables: Option<Vec<Slot>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub battle_boosters: Option<Vec<Slot>>,
}

#[derive(Default, Clone, Serialize, Deserialize, ToSchema)]
pub struct Details {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub loadout: Option<Setup>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub crew: Option<Vec<CrewMember>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub partial: Option<bool>,
}
impl Tank {
    pub fn loadout(&self) -> Option<&Setup> {
        self.details.as_ref()?.loadout.as_ref()
    }
}
#[derive(Clone, PartialEq, Serialize, Deserialize, ToSchema)]
#[serde(rename_all = "camelCase")]
pub struct CrewMember {
    pub filled: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub role: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub role_user_name: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub role_level: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub skills: Option<Vec<Skill>>,
}
#[derive(Clone, PartialEq, Serialize, Deserialize, ToSchema)]
#[serde(rename_all = "camelCase")]
pub struct Skill {
    pub name: Option<String>,
    pub user_name: Option<String>,
    pub level: Option<f64>,
}
impl Skill {
    fn order(&self) -> (u8, &str) {
        if self.level.unwrap_or_default() < 100.0 {
            return (5, "");
        }
        let key = self.name.as_deref().unwrap_or_default();
        let label = self.user_name.as_deref().unwrap_or_default();
        if key == "brotherhood" || key.ends_with("_brotherhood") || label == "Боевое братство"
        {
            return (0, key);
        }
        let rank = match key {
            "repair" => 1,
            "camouflage" => 2,
            "fireFighting" => 3,
            _ => match label {
                "Ремонт" => 1,
                "Маскировка" => 2,
                "Пожаротушение" => 3,
                _ => 4,
            },
        };
        (rank, if key.is_empty() { label } else { key })
    }
}

// Stable sorting preserves the training order of unfinished skills.
pub fn sort_skills(crew: &mut [CrewMember]) {
    for member in crew {
        if let Some(skills) = &mut member.skills {
            skills.sort_by(|a, b| a.order().cmp(&b.order()));
        }
    }
}

impl Tank {
    pub fn sort_skills(&mut self) {
        if let Some(crew) = self.details.as_mut().and_then(|d| d.crew.as_mut()) {
            sort_skills(crew)
        }
    }
}

#[derive(Serialize, Deserialize, ToSchema, PartialEq, Clone, Hash)]
pub struct Slot {
    pub name: String,
    #[serde(default)]
    pub icon: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub count: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub variant: Option<String>,
}
