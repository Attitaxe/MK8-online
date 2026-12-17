use serde_json::Value;
use std::sync::OnceLock;

pub fn language(value: &str) -> &str {
    match value {
        "pt-BR" | "es" => value,
        _ => "en",
    }
}

fn catalogs() -> &'static [Value; 2] {
    static CATALOGS: OnceLock<[Value; 2]> = OnceLock::new();
    CATALOGS.get_or_init(|| {
        [
            serde_json::from_str(include_str!("../../../apps/launcher/web/en.json")).unwrap(),
            serde_json::from_str(include_str!("../../../apps/launcher/web/es.json")).unwrap(),
        ]
    })
}

fn rules() -> &'static Vec<(&'static str, &'static str)> {
    static RULES: OnceLock<Vec<(&str, &str)>> = OnceLock::new();
    RULES.get_or_init(|| {
        let catalogs = catalogs();
        let mut rules = Vec::new();
        for (source, en) in catalogs[0].as_object().unwrap() {
            if source.contains('{') {
                for template in [
                    Some(source.as_str()),
                    en.as_str(),
                    catalogs[1][source].as_str(),
                ]
                .into_iter()
                .flatten()
                {
                    rules.push((source.as_str(), template));
                }
            }
        }
        rules.sort_by_key(|(source, _)| std::cmp::Reverse(source.len()));
        rules
    })
}

fn nested(source: &str, index: usize) -> bool {
    if source.starts_with("== Etapa ") || source.starts_with("Etapa ") {
        return matches!(index, 2 | 4);
    }
    index == 0
        && (source.starts_with("Preparação interrompida:")
            || source.starts_with("Preparação completa:")
            || source.starts_with("Importação anterior incompleta (")
            || source.starts_with("A importação anterior está incompleta (")
            || source.starts_with("Falha de integridade no pacote ")
            || source.starts_with("{0} O Booster Course Pass")
            || source.starts_with("{0} Execute uma preparação completa")
            || source.starts_with("Falha na importação (")
            || matches!(
                source,
                "ValueError: {0}" | "RuntimeError: {0}" | "Erro: {0}" | "erro: {0}"
            ))
}

fn capture<'a>(template: &str, text: &'a str) -> Option<Vec<&'a str>> {
    let Some(start) = template.find('{') else {
        return (text == template).then(Vec::new);
    };
    let text = text.strip_prefix(&template[..start])?;
    let end = template[start..].find('}')? + start;
    let index = template[start + 1..end].parse::<usize>().ok()?;
    if index > 20 {
        return None;
    }
    let rest = &template[end + 1..];
    if !rest.contains('{') {
        let value = text.strip_suffix(rest)?;
        let mut fields = vec![""; index + 1];
        fields[index] = value;
        return Some(fields);
    }
    let literal = rest.split('{').next()?;
    for (length, _) in text.match_indices(literal) {
        if let Some(mut fields) = capture(rest, &text[length..]) {
            fields.resize(fields.len().max(index + 1), "");
            fields[index] = &text[..length];
            return Some(fields);
        }
    }
    None
}

fn render(template: &str, fields: &[&str], source: &str, code: &str, depth: usize) -> String {
    let mut rest = template;
    let mut output = String::new();
    while let Some(start) = rest.find('{') {
        let Some(end) = rest[start..].find('}').map(|end| end + start) else {
            break;
        };
        let Ok(index) = rest[start + 1..end].parse::<usize>() else {
            break;
        };
        let Some(value) = fields.get(index) else {
            break;
        };
        output.push_str(&rest[..start]);
        output.push_str(&if nested(source, index) {
            translate_inner(code, value, depth + 1)
        } else {
            (*value).into()
        });
        rest = &rest[end + 1..];
    }
    output.push_str(rest);
    output
}

fn translate_inner(code: &str, text: &str, depth: usize) -> String {
    let key = text.trim();
    if key.is_empty() || depth > 6 {
        return text.into();
    }
    if key.contains('\n') {
        return text
            .split_inclusive('\n')
            .map(|line| translate_inner(code, line, depth + 1))
            .collect();
    }
    let catalogs = catalogs();
    let english = catalogs[0].as_object().unwrap();
    let mut matched = english
        .get_key_value(key)
        .map(|(source, _)| (source.as_str(), Vec::new()));
    if matched.is_none() {
        for catalog in catalogs {
            matched = catalog
                .as_object()
                .unwrap()
                .iter()
                .find(|(source, target)| !source.contains('{') && target.as_str() == Some(key))
                .map(|(source, _)| (source.as_str(), Vec::new()));
            if matched.is_some() {
                break;
            }
        }
    }
    if matched.is_none() {
        for &(source, template) in rules() {
            if let Some(fields) = capture(template, key) {
                matched = Some((source, fields));
                break;
            }
        }
    }
    let Some((source, fields)) = matched else {
        return text.into();
    };
    let target = match code {
        "pt-BR" => source,
        "es" => catalogs[1][source]
            .as_str()
            .or_else(|| catalogs[0][source].as_str())
            .unwrap_or(source),
        _ => catalogs[0][source].as_str().unwrap_or(source),
    };
    let translated = if fields.is_empty() {
        target.into()
    } else {
        render(target, &fields, source, code, depth)
    };
    let start = text.find(key).unwrap();
    format!(
        "{}{}{}",
        &text[..start],
        translated,
        &text[start + key.len()..]
    )
}

pub fn translate(code: &str, text: &str) -> String {
    translate_inner(language(code), text, 0)
}

pub fn source(text: &str) -> String {
    translate_inner("pt-BR", text, 0)
}

pub fn tool(text: &str) -> String {
    translate(
        &std::env::var("MK8_TOOL_LANGUAGE").unwrap_or_default(),
        text,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn selected_language_and_english_fallback() {
        assert_eq!(translate("en", "Preparando o jogo."), "Preparing the game.");
        // (#207) RecompLauncher's Easy Setup shows this English text for a short base package copy.
        assert!(translate(
            "en",
            "O pacote do jogo base está incompleto: o arquivo termina antes do conteúdo que a tabela dele lista. Copie ou baixe o arquivo inteiro de novo; um arquivo dividido em partes (00, 01…) também causa isso."
        )
        .starts_with("The base game package is incomplete"));
        assert_eq!(
            translate("fr", "Preparando o jogo."),
            translate("en", "Preparando o jogo.")
        );
        let spanish = translate("es", "Preparando o jogo.");
        assert_ne!(spanish, "Preparando o jogo.");
        assert_eq!(source(&spanish), "Preparando o jogo.");
    }

    #[test]
    fn template_fields_keep_literal_delimiters_inside_paths() {
        assert_eq!(
            capture("Path {0}.", "Path C:\\Instalar\\game.nca."),
            Some(vec!["C:\\Instalar\\game.nca"])
        );
        let raw = "installed /tmp/Instalar (old) (1 bytes)";
        let translated = translate("es", raw);
        assert!(translated.contains("/tmp/Instalar (old)"));
        assert_eq!(translate("en", &translated), raw);
    }

    #[test]
    fn nested_diagnostics_preserve_data_fields() {
        let raw = "ValueError: DLC: arquivo não corresponde ao perfil: Instalar";
        let translated = translate("en", raw);
        assert_eq!(
            translated,
            "ValueError: DLC: file does not match the profile: Instalar"
        );
        assert_eq!(source(&translated), raw);
        let raw = "DLC: arquivo não corresponde ao perfil: C:\\Instalar\\{1}.nca";
        assert!(translate("es", raw).ends_with("C:\\Instalar\\{1}.nca"));
    }
}
