use super::*;
use std::fs::File;
use std::io::Read;
use std::path::PathBuf;
use zip::ZipArchive;

const GROUPS: &[(&str, &str)] = &[
    ("small", "gui/maps/shop/vehicles/180x135/"),
    ("large", "gui/maps/shop/vehicles/600x450/"),
    ("nation", "gui/maps/icons/flags/60x40/"),
    ("item", "gui/maps/icons/artefact/"),
    ("shell", "gui/maps/icons/shell/big/"),
    ("module", "gui/maps/icons/modules/"),
    ("role", "gui/maps/icons/tankmen/roles/30x30/"),
];
const LIMIT: u64 = 4_000_000;

struct Entry {
    source: Arc<Mutex<ZipArchive<File>>>,
    name: String,
}
#[derive(Default)]
pub struct Catalog {
    entries: Map<String, Entry>,
    standalone: bool,
}

fn valid_file(name: &str) -> bool {
    name.strip_suffix(".png").is_some_and(|stem| {
        (1..=100).contains(&stem.len())
            && stem
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-'))
    })
}

impl Catalog {
    fn index(&mut self, archive: ZipArchive<File>) {
        // Keep the index and its file together even if the archive is replaced.
        let source = Arc::new(Mutex::new(archive));
        let archive = source.lock().unwrap();
        for name in archive.file_names() {
            let Some((folder, file)) = name.rsplit_once('/') else {
                continue;
            };
            if !valid_file(file) {
                continue;
            }
            let Some((group, _)) = GROUPS.iter().find(|(group, dir)| {
                if self.standalone {
                    folder == *group
                } else {
                    folder == dir.trim_end_matches('/')
                }
            }) else {
                continue;
            };
            self.entries.insert(
                format!("{group}/{file}"),
                Entry {
                    source: source.clone(),
                    name: name.into(),
                },
            );
        }
    }

    fn read(&self, group: &str, file: &str) -> Option<Vec<u8>> {
        let entry = self.entries.get(&format!("{group}/{file}")).or_else(|| {
            if group == "small" {
                self.entries.get(&format!("large/{file}"))
            } else {
                None
            }
        })?;
        let mut archive = entry.source.lock().ok()?;
        let image = archive.by_name(&entry.name).ok()?;
        if image.size() > LIMIT {
            return None;
        }
        let mut bytes = Vec::with_capacity(image.size() as usize);
        image.take(LIMIT + 1).read_to_end(&mut bytes).ok()?;
        (bytes.len() <= LIMIT as usize && bytes.starts_with(b"\x89PNG\r\n\x1a\n")).then_some(bytes)
    }
}

pub fn catalog() -> Catalog {
    let mut index = Catalog::default();
    let default = PathBuf::from("/data/clan-art.zip");
    let pack = std::env::var_os("CLAN_ART_PACK")
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .or_else(|| default.is_file().then_some(default));
    if let Some(path) = pack {
        let f = File::open(&path)
            .unwrap_or_else(|e| panic!("Cannot open image pack {}: {e}", path.display()));
        index.standalone = true;
        index.index(ZipArchive::new(f).expect("Invalid Clan Cards image pack"));
        assert!(
            index.entries.keys().any(|k| k.starts_with("large/")),
            "No vehicle previews in Clan Cards image pack"
        );
        eprintln!("Clan Cards image pack: {} entries", index.entries.len());
        return index;
    }
    let base =
        PathBuf::from(std::env::var("TANKI_DIR").unwrap_or_else(|_| "C:/Games/Tanki".into()));
    for n in 1..=2 {
        let Ok(file) = File::open(base.join(format!("res/packages/gui-part{n}.pkg"))) else {
            continue;
        };
        if let Ok(archive) = ZipArchive::new(file) {
            index.index(archive)
        }
    }
    index
}

pub async fn image(
    State(app): State<Shared>,
    Path((group, file)): Path<(String, String)>,
    headers: HeaderMap,
) -> Result<impl IntoResponse, Code> {
    if (!app.art.standalone && headers.contains_key("x-forwarded-for"))
        || !GROUPS.iter().any(|(id, _)| *id == group)
        || !valid_file(&file)
    {
        return Err(Code::NOT_FOUND);
    }
    let data = tokio::task::spawn_blocking(move || app.art.read(&group, &file))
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
