use super::*;
use std::fs::File;
use std::io::{Read, Seek, SeekFrom};
use std::path::PathBuf;

// Only local previews and the icon folders used by the cards are indexed.
const ICONS: &[(&str, &str)] = &[
    ("nation", "gui/maps/icons/flags/60x40/"),
    ("item", "gui/maps/icons/artefact/"),
    ("shell", "gui/maps/icons/shell/big/"),
    ("module", "gui/maps/icons/modules/"),
    ("role", "gui/maps/icons/tankmen/roles/30x30/"),
];
pub struct Entry {
    path: PathBuf,
    offset: u64,
    len: u64,
    stored: bool,
}
pub type Catalog = Map<String, Entry>;
pub fn catalog() -> Catalog {
    let mut index = Map::new();
    let base =
        PathBuf::from(std::env::var("TANKI_DIR").unwrap_or_else(|_| "C:/Games/Tanki".into()));
    for n in 1..=2 {
        let file = base.join(format!("res/packages/gui-part{n}.pkg"));
        let Ok(f) = File::open(&file) else { continue };
        let Ok(mut archive) = zip::ZipArchive::new(f) else {
            continue;
        };
        let paths = archive
            .file_names()
            .filter(|s| {
                (s.starts_with("gui/maps/shop/vehicles/")
                    || ICONS.iter().any(|(_, dir)| s.starts_with(dir)))
                    && s.ends_with(".png")
            })
            .map(str::to_owned)
            .collect::<Vec<_>>();
        for path in paths {
            let Ok(item) = archive.by_name(&path) else {
                continue;
            };
            if item.size() > 4000000 {
                continue;
            }
            index.insert(
                path,
                Entry {
                    path: file.clone(),
                    offset: item.data_start(),
                    len: item.size(),
                    stored: item.compression() == zip::CompressionMethod::Stored,
                },
            );
        }
    }
    index
}
pub async fn image(
    State(app): State<Shared>,
    Path((size, file)): Path<(String, String)>,
    headers: HeaderMap,
) -> Result<impl IntoResponse, Code> {
    if headers.contains_key("x-forwarded-for")
        || !(matches!(size.as_str(), "small" | "large") || ICONS.iter().any(|(id, _)| *id == size))
        || file.contains(['/', '\\'])
    {
        return Err(Code::NOT_FOUND);
    }
    let dim = if size == "large" {
        "600x450"
    } else {
        "180x135"
    };
    let data = tokio::task::spawn_blocking(move || {
        let (key, entry) = if let Some((_, dir)) = ICONS.iter().find(|(id, _)| *id == size) {
            app.art.get_key_value(&format!("{dir}{file}"))?
        } else {
            app.art
                .get_key_value(&format!("gui/maps/shop/vehicles/{dim}/{file}"))
                .or_else(|| {
                    app.art
                        .get_key_value(&format!("gui/maps/shop/vehicles/600x450/{file}"))
                })?
        };
        let mut f = File::open(&entry.path).ok()?;
        let mut bytes = Vec::new();
        if entry.stored {
            f.seek(SeekFrom::Start(entry.offset)).ok()?;
            f.take(entry.len).read_to_end(&mut bytes).ok()?;
        } else {
            let mut z = zip::ZipArchive::new(f).ok()?;
            z.by_name(key)
                .ok()?
                .take(4000000)
                .read_to_end(&mut bytes)
                .ok()?;
        }
        bytes.starts_with(b"\x89PNG").then_some(bytes)
    })
    .await
    .ok()
    .flatten()
    .ok_or(Code::NOT_FOUND)?;
    Ok((
        [
            ("content-type", "image/png"),
            ("cache-control", "private, max-age=3600"),
            ("cross-origin-resource-policy", "same-origin"),
        ],
        data,
    ))
}
