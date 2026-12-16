use super::*;
use std::fs::File;
use std::io::Read;
use std::path::PathBuf;
use zip::ZipArchive;

const GROUPS: &[&str] = &[
    "small", "large", "nation", "item", "shell", "module", "role", "skill",
];
const LIMIT: u64 = 4_000_000;

#[derive(Default)]
pub struct Catalog(Option<Mutex<ZipArchive<File>>>);

fn valid_file(name: &str) -> bool {
    name.strip_suffix(".png").is_some_and(|stem| {
        (1..=100).contains(&stem.len())
            && stem
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-'))
    })
}

impl Catalog {
    fn read(&self, group: &str, file: &str) -> Option<Vec<u8>> {
        let mut archive = self.0.as_ref()?.lock().ok()?;
        let mut name = format!("{group}/{file}");
        if group == "small" && archive.index_for_name(&name).is_none() {
            name = format!("large/{file}");
        }
        let image = archive.by_name(&name).ok()?;
        if image.size() > LIMIT {
            return None;
        }
        let mut bytes = Vec::with_capacity(image.size() as usize);
        image.take(LIMIT + 1).read_to_end(&mut bytes).ok()?;
        (bytes.len() <= LIMIT as usize && bytes.starts_with(b"\x89PNG\r\n\x1a\n")).then_some(bytes)
    }
}

pub fn catalog() -> Catalog {
    let pack = std::env::var_os("CLAN_ART_PACK")
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .or_else(|| {
            ["/data/clan-art.zip", "clan-art.zip", "dist/clan-art.zip"]
                .into_iter()
                .map(PathBuf::from)
                .find(|path| path.is_file())
        });
    let Some(path) = pack else {
        eprintln!("No clan-art.zip found. Serving without images.");
        return Catalog::default();
    };
    let file = File::open(&path)
        .unwrap_or_else(|e| panic!("Cannot open image pack {}: {e}", path.display()));
    let archive = ZipArchive::new(file).expect("Invalid Clan Tanks Manager image pack");
    assert!(
        archive
            .file_names()
            .any(|name| name.strip_prefix("large/").is_some_and(valid_file)),
        "No vehicle previews in Clan Tanks Manager image pack"
    );
    eprintln!("Clan Tanks Manager image pack: {} entries", archive.len());
    Catalog(Some(Mutex::new(archive)))
}

/// Получить изображение из каталога
#[utoipa::path(get,path="/art/{size}/{file}",tag="Сервис",operation_id="art_image",
params(("size"=String,Path,description="small, large, nation, item, shell, module, role, skill"),("file"=String,Path,description="Имя PNG")),
responses((status=200,description="Успешный ответ",body=Vec<u8>,content_type="image/png"),
(status=404,description="Нет данных",body=api::Error)))]
pub async fn image(
    State(app): State<Shared>,
    Path((size, file)): Path<(String, String)>,
) -> Result<impl IntoResponse, Code> {
    if !GROUPS.contains(&size.as_str()) || !valid_file(&file) {
        return Err(Code::NOT_FOUND);
    }
    let data = tokio::task::spawn_blocking(move || app.art.read(&size, &file))
        .await
        .ok()
        .flatten()
        .ok_or(Code::NOT_FOUND)?;
    Ok((
        [
            ("content-type", "image/png"),
            ("cache-control", "private, max-age=3600"),
            ("cross-origin-resource-policy", "same-origin"),
            ("x-content-type-options", "nosniff"),
        ],
        data,
    ))
}
