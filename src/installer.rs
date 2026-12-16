use super::*;
use axum::body::Bytes;
use hmac::{Hmac, Mac};

const VERSION: &str = env!("CARGO_PKG_VERSION");
const GAME: &str = "1.47.0.0";

pub struct Installer {
    file: Option<Bytes>,
    site: String,
    signing: Option<Hmac<Sha256>>,
}

fn valid_site(site: &str) -> bool {
    let Some((host, path)) = site
        .strip_prefix("https://")
        .or_else(|| site.strip_prefix("http://"))
        .map(|s| s.split_once('/').unwrap_or((s, "")))
    else {
        return false;
    };
    let (domain, port) = host.split_once(':').unwrap_or((host, "80"));
    (site.starts_with("https://") || domain == "127.0.0.1")
        && !domain.is_empty()
        && domain
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'.' | b'-'))
        && port.parse::<u16>().is_ok_and(|p| p > 0)
        && port.bytes().all(|c| c.is_ascii_digit())
        && (path.is_empty()
            || path.split('/').all(|seg| {
                !seg.is_empty()
                    && seg
                        .bytes()
                        .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'_' | b'-'))
            }))
}

impl Installer {
    pub fn load(key: &str) -> Self {
        let site = std::env::var("CLAN_SITE_URL")
            .unwrap_or_default()
            .trim()
            .trim_end_matches('/')
            .to_owned();
        assert!(
            site.is_empty() || valid_site(&site),
            "Invalid CLAN_SITE_URL: expected HTTPS site base including optional path"
        );
        let signing = (!key.is_empty() && !site.is_empty()).then(|| {
            let mut mac = Hmac::<Sha256>::new_from_slice(key.as_bytes()).expect("HMAC key");
            mac.update(b"ctm-install-v1");
            mac.update(site.as_bytes());
            mac
        });
        let file = std::fs::read(format!("dist/clan.cards_{VERSION}.mtmod"))
            .ok()
            .filter(|b| b.starts_with(b"PK"))
            .map(Bytes::from);
        Self {
            site,
            signing,
            file,
        }
    }
}
fn sign(mut mac: Hmac<Sha256>, nonce: &str) -> String {
    mac.update(nonce.as_bytes());
    format!("{nonce}{:x}", mac.finalize().into_bytes())
}

impl Installer {
    pub fn accepts(&self, token: &str) -> bool {
        let Some(mac) = &self.signing else {
            return false;
        };
        if token.len() != 96 || !token.bytes().all(|c| c.is_ascii_hexdigit()) {
            return false;
        }
        let expected = sign(mac.clone(), &token[..32]);
        Sha256::digest(expected) == Sha256::digest(token)
    }
}
/// Версии и доступность установки
#[utoipa::path(get,path="/api/mod",tag="Установка",operation_id="installer_info",
responses((status=200,description="Успешный ответ",body=api::ModInfo)))]
pub async fn info(State(app): State<Shared>) -> impl IntoResponse {
    let i = &app.installer;
    (
        [("cache-control", "no-store")],
        Json(api::ModInfo {
            version: VERSION.into(),
            game: GAME.into(),
            site: i.site.clone(),
            available: i.file.is_some(),
            sync: i.signing.is_some(),
        }),
    )
}
/// Скачать файл мода
#[utoipa::path(get,path="/api/mod/file",tag="Установка",operation_id="installer_file",
responses((status=200,description="Успешный ответ",body=Vec<u8>,content_type="application/octet-stream"),
(status=404,description="Нет данных",body=api::Error)))]
pub async fn file(State(app): State<Shared>) -> Result<impl IntoResponse, Code> {
    let bytes = app.installer.file.clone().ok_or(Code::NOT_FOUND)?;
    Ok((
        [
            ("content-type", "application/octet-stream"),
            ("x-ctm-version", VERSION),
            ("cache-control", "no-store"),
            ("x-content-type-options", "nosniff"),
        ],
        bytes,
    ))
}
/// Создать персональную конфигурацию. Не передавайте ключ другим игрокам
#[utoipa::path(post,path="/api/mod/config",tag="Установка",operation_id="installer_config",
responses((status=200,description="Успешный ответ",body=api::ModConfig),
(status=403,description="Операция запрещена",body=api::Error),
(status=500,description="Ошибка сервера",body=api::Error)))]
pub async fn config(State(app): State<Shared>) -> Result<impl IntoResponse, Code> {
    let installer = &app.installer;
    let mac = installer.signing.clone().ok_or(Code::FORBIDDEN)?;
    let mut nonce = [0u8; 16];
    getrandom::fill(&mut nonce).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
    let key = sign(mac, &format!("{:032x}", u128::from_be_bytes(nonce)));
    Ok((
        [
            ("cache-control", "private, no-store"),
            ("x-content-type-options", "nosniff"),
        ],
        Json(api::ModConfig {
            url: format!("{}/v1/sync", installer.site),
            key,
            enabled: true,
            publish_hangar: true,
        }),
    ))
}

#[cfg(test)]
mod tests {
    #[test]
    fn site() {
        for site in [
            "https://example.org",
            "https://example.org:8443/ctm",
            "http://127.0.0.1:8787",
        ] {
            assert!(super::valid_site(site))
        }
        for site in [
            "http://example.org",
            "https://x/..",
            "https://x?redirect=1",
            "https://a@b",
            "https://x//ctm",
        ] {
            assert!(!super::valid_site(site))
        }
    }
}
