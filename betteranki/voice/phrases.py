"""Command phrases by language. The "*" entries apply to all eight command languages."""

# Display labels for the two rating scales, also used to hint short utterances in Auto.
RATING_LABELS = {
    "en": ("again", "hard", "good", "easy", "pass", "fail"),
    "it": ("di nuovo", "difficile", "bene", "facile", "promossa", "bocciata"),
    "es": ("otra vez", "difícil", "bien", "fácil", "acierto", "fallo"),
    "fr": ("à revoir", "difficile", "correct", "facile", "réussite", "échec"),
    "pt": ("outra vez", "difícil", "bom", "fácil", "acerto", "erro"),
    "de": ("nochmal", "schwer", "gut", "einfach", "bestanden", "nicht bestanden"),
    "hu": ("újra", "nehéz", "jó", "könnyű", "sikerült", "nem sikerült"),
    "pl": ("jeszcze raz", "trudna", "dobra", "łatwa", "zaliczone", "niezaliczone"),
}

RATING_WORDS_AGAIN = {
    "en": ("again", "repeat"),
    "it": ("di nuovo", "ancora", "ripeti", "ripetere", "da capo"),
    "es": ("otra vez", "de nuevo", "nuevamente", "repetir", "repite"),
    "fr": ("a revoir", "encore", "encore une fois", "de nouveau", "revoir", "repeter", "repete"),
    "pt": ("outra vez", "de novo", "novamente", "repetir", "repita", "repete"),
    "de": ("nochmal", "noch einmal", "nochmals", "wieder", "wiederholen"),
    "hu": ("ujra", "ismet", "megint", "meg egyszer", "ismetles"),
    "pl": ("jeszcze raz", "ponownie", "znowu", "powtorz", "powtorzyc"),
}

RATING_WORDS_HARD = {
    "en": ("hard", "difficult"),
    "it": ("difficile", "duro", "dura"),
    "es": ("dificil", "duro", "dura"),
    "fr": ("difficile", "dur", "dure"),
    "pt": ("dificil", "duro", "dura"),
    "de": ("schwer", "schwierig"),
    "hu": ("nehez",),
    "pl": ("trudna", "trudne", "trudny", "trudno", "ciezka", "ciezkie", "ciezki"),
}

RATING_WORDS_GOOD = {
    "en": ("good",),
    "it": ("bene", "buono", "buona"),
    "es": ("bien", "bueno", "buena"),
    "fr": ("correct", "correcte", "bien", "bon", "bonne"),
    "pt": ("bom", "boa", "bem"),
    "de": ("gut",),
    "hu": ("jo",),
    "pl": ("dobra", "dobre", "dobry", "dobrze"),
}

RATING_WORDS_EASY = {
    "en": ("easy", "e z", "ez"),
    "it": ("facile", "semplice"),
    "es": ("facil", "sencillo", "sencilla"),
    "fr": ("facile", "simple"),
    "pt": ("facil", "simples"),
    "de": ("einfach", "leicht"),
    "hu": ("konnyu", "egyszeru"),
    "pl": ("latwa", "latwe", "latwy", "latwo"),
}

RATING_WORDS_PASS = {
    "en": ("pass", "passed"),
    "it": ("promossa", "promosso", "superata", "superato", "passata", "passato"),
    "es": (
        "acierto", "acertada", "acertado", "aprobada", "aprobado", "acerte", "acerto", "pase", "paso",
    ),
    "fr": ("reussite", "reussi", "reussie", "valide", "validee", "passe", "passee", "j ai reussi"),
    "pt": ("acerto", "acertou", "acertei", "aprovado", "aprovada", "passou", "passei", "passe"),
    "de": ("bestanden", "geschafft"),
    "hu": ("sikerult", "sikeres", "atment", "atmentem"),
    "pl": (
        "zaliczone", "zaliczona", "zaliczony", "zdane", "zdana", "zdany", "zaliczylem", "zaliczylam",
        "zdalem", "zdalam", "udane",
    ),
}

RATING_WORDS_FAIL = {
    "en": ("fail", "failed"),
    "it": (
        "bocciata", "bocciato", "fallita", "fallito", "non superata", "non superato", "non passata",
        "non passato",
    ),
    "es": (
        "fallo", "fallida", "fallido", "falle", "suspendida", "suspendido", "suspenso", "suspensa",
        "no aprobada", "no aprobado", "no acertada", "no acertado", "no pase", "no paso",
    ),
    "fr": (
        "echec", "echoue", "echouee", "j ai echoue", "ratee", "j ai rate", "pas reussi", "pas reussie",
        "non reussi", "non reussie", "pas valide", "pas validee",
    ),
    "pt": (
        "erro", "errou", "errei", "falha", "falhou", "falhei", "reprovado", "reprovada", "nao passou",
        "nao passei", "nao acertei", "nao acertou", "nao aprovado", "nao aprovada",
    ),
    "de": ("nicht bestanden", "durchgefallen", "fehlgeschlagen", "nicht geschafft"),
    "hu": ("nem sikerult", "sikertelen", "megbukott", "megbuktam", "elbukott", "elbuktam"),
    "pl": (
        "niezaliczone", "niezaliczona", "niezaliczony", "nie zaliczone", "nie zaliczona", "nie zaliczony",
        "niezdane", "nie zdane", "niezdana", "nie zdana", "niezdany", "nie zdany", "oblane", "oblana",
        "oblany", "nie zdalem", "nie zdalam", "nie zaliczylem", "nie zaliczylam", "nieudane",
    ),
}

RATING_LEAD_INS = {
    "en": (
        "ok", "okay", "i think", "this one was", "this one is", "this was", "this is", "that one was",
        "that one is", "that was", "that is", "mark it as", "mark it", "mark this as", "mark this",
        "rate it as", "rate it", "rate this as", "rate this", "i d say", "i would say",
        "rate", "grade", "score", "grade it", "score it", "grade it as", "score it as",
    ),
    "it": (
        "questa e", "questa era", "questo e", "questo era", "segna come", "segnala come", "segnalo come",
        "valuta come", "valutala come", "valutalo come", "metti", "dai", "direi",
    ),
    "es": (
        "esta es", "esta era", "este es", "este era", "esto es", "esto era", "marca como", "marcala como",
        "marcalo como", "califica como", "calificala como", "calificalo como", "puntua como", "pon",
        "diria",
    ),
    "fr": (
        "celle ci est", "celle ci etait", "celui ci est", "celui ci etait", "c est", "c etait",
        "marque comme", "marque la comme", "marque le comme", "note comme", "note la comme",
        "note le comme", "evalue comme", "je dirais",
    ),
    "pt": (
        "esta e", "esta era", "este e", "este era", "esse e", "esse era", "essa e", "essa era", "isso e",
        "isso era", "marque como", "marca como", "marcar como", "avalie como", "avalia como",
        "avaliar como", "classifique como", "eu diria",
    ),
    "de": (
        "das ist", "das war", "diese ist", "diese war", "dieser ist", "dieser war", "dieses ist",
        "dieses war", "markiere als", "markiere es als", "markiere sie als", "bewerte als",
        "bewerte es als", "bewerte sie als", "ich wurde sagen", "ich wuerde sagen",
    ),
    "hu": ("ez", "ez volt", "jelold", "jelold meg", "ertekeld", "ertekeld ugy", "azt mondanam"),
    "pl": (
        "to jest", "to bylo", "to byla", "ta jest", "ta byla", "ten jest", "ten byl", "oznacz jako",
        "ocen jako", "daj", "powiedzialbym", "powiedzialabym",
    ),
}

SHOW_PHRASES = {
    "en": (
        "show", "reveal", "show answer", "show the answer", "show me answer", "show me the answer",
        "show answered", "show the answered", "show me the answered", "show answers", "show the answers",
        "reveal answer", "reveal the answer", "show result", "show the result", "show me result",
        "show me the result", "reveal result", "reveal the result", "show results", "show the results",
        "show me results", "show me the results", "reveal results", "reveal the results", "show solution",
        "show the solution", "show me the solution", "reveal solution", "reveal the solution", "flip card",
        "flip the card", "show back", "show the back", "turn over", "turn the card", "turn over the card",
        "turn the card over",
    ),
    "it": (
        "mostra", "mostrala", "mostralo", "rivela", "svela", "scopri", "gira la carta", "mostra risposta",
        "mostra la risposta", "mostrami risposta", "mostrami la risposta", "mostra risultato",
        "mostra il risultato", "mostrami risultato", "mostrami il risultato", "mostra risultati",
        "mostra i risultati", "mostrami risultati", "mostrami i risultati", "mostra soluzione",
        "mostra la soluzione", "mostrami la soluzione", "rivela risposta", "rivela la risposta",
        "rivela risultato", "rivela il risultato", "rivela risultati", "rivela i risultati",
        "rivela la soluzione", "svela la risposta", "svela il risultato", "svela i risultati",
        "scopri la risposta", "scopri il risultato", "scopri i risultati", "vedi risposta",
        "vedi la risposta", "vedi risultato", "vedi il risultato", "vedi risultati", "vedi i risultati",
        "fai vedere la risposta", "fammi vedere la risposta", "fai vedere il risultato",
        "fammi vedere il risultato", "fai vedere i risultati", "fammi vedere i risultati",
    ),
    "es": (
        "muestra", "mostrar", "ensena", "ensenar", "revela", "revelar", "voltea la carta", "gira la carta",
        "muestra respuesta", "muestra la respuesta", "mostra la respuesta", "mostrar respuesta", "mostrar la respuesta",
        "muestrame respuesta", "muestrame la respuesta", "ensename la respuesta", "ensenar la respuesta",
        "revela respuesta", "revela la respuesta", "revelar respuesta", "revelar la respuesta",
        "muestra resultado", "muestra el resultado", "mostrar resultado", "mostrar el resultado",
        "muestrame resultado", "muestrame el resultado", "ensename el resultado", "muestra resultados",
        "muestra los resultados", "mostrar resultados", "mostrar los resultados", "muestrame resultados",
        "muestrame los resultados", "ensename los resultados", "revela resultado", "revela el resultado",
        "revela resultados", "revela los resultados", "muestra solucion", "muestra la solucion",
        "mostrar solucion", "mostrar la solucion", "ver respuesta", "ver la respuesta", "ver resultado",
        "ver el resultado", "ver resultados", "ver los resultados",
    ),
    "fr": (
        "affiche", "afficher", "montre", "montrer", "revele", "reveler", "devoile", "devoiler",
        "retourne la carte", "affiche reponse", "affiche la reponse", "afficher reponse",
        "afficher la reponse", "montre reponse", "montre la reponse", "montre moi la reponse",
        "montrer reponse", "montrer la reponse", "revele reponse", "revele la reponse",
        "reveler la reponse", "devoile la reponse", "devoiler la reponse", "affiche resultat",
        "affiche le resultat", "afficher resultat", "afficher le resultat", "montre resultat",
        "montre le resultat", "montre moi le resultat", "montrer resultat", "montrer le resultat",
        "affiche resultats", "affiche les resultats", "afficher resultats", "afficher les resultats",
        "montre resultats", "montre les resultats", "montre moi les resultats", "montrer resultats",
        "montrer les resultats", "revele le resultat", "revele les resultats", "devoile le resultat",
        "devoile les resultats", "affiche la solution", "afficher la solution", "montre la solution",
        "montre moi la solution", "voir la reponse", "voir le resultat", "voir les resultats",
    ),
    "pt": (
        "mostra", "mostre", "mostrar", "exibe", "exiba", "exibir", "revela", "revele", "revelar",
        "vira a carta", "vire a carta", "mostra resposta", "mostra a resposta", "mostre resposta",
        "mostre a resposta", "mostrar resposta", "mostrar a resposta", "me mostra a resposta",
        "mostra me a resposta", "exibe resposta", "exibe a resposta", "exiba a resposta",
        "exibir resposta", "exibir a resposta", "revela resposta", "revela a resposta",
        "revele a resposta", "revelar a resposta", "mostra resultado", "mostra o resultado",
        "mostre resultado", "mostre o resultado", "mostrar resultado", "mostrar o resultado",
        "me mostra o resultado", "mostra resultados", "mostra os resultados", "mostre resultados",
        "mostre os resultados", "mostrar resultados", "mostrar os resultados", "me mostra os resultados",
        "exibe o resultado", "exibir o resultado", "exibe os resultados", "exibir os resultados",
        "revela o resultado", "revela os resultados", "mostra solucao", "mostra a solucao",
        "mostre a solucao", "mostrar a solucao", "ver resposta", "ver a resposta", "ver resultado",
        "ver o resultado", "ver resultados", "ver os resultados",
    ),
    "de": (
        "zeig", "zeige", "zeigen", "anzeigen", "aufdecken", "decke auf", "karte umdrehen",
        "dreh die karte um", "zeig antwort", "zeig die antwort", "zeige antwort", "zeige die antwort",
        "zeig mir die antwort", "zeige mir die antwort", "antwort zeigen", "antwort anzeigen",
        "die antwort zeigen", "die antwort anzeigen", "antwort aufdecken", "die antwort aufdecken",
        "zeig ergebnis", "zeig das ergebnis", "zeige ergebnis", "zeige das ergebnis",
        "zeig mir das ergebnis", "zeige mir das ergebnis", "ergebnis zeigen", "ergebnis anzeigen",
        "das ergebnis zeigen", "das ergebnis anzeigen", "ergebnis aufdecken", "zeig ergebnisse",
        "zeig die ergebnisse", "zeige ergebnisse", "zeige die ergebnisse", "zeig mir die ergebnisse",
        "zeige mir die ergebnisse", "ergebnisse zeigen", "ergebnisse anzeigen", "die ergebnisse zeigen",
        "die ergebnisse anzeigen", "zeig losung", "zeig die losung", "zeige losung", "zeige die losung",
        "losung zeigen", "losung anzeigen", "die losung zeigen", "die losung anzeigen", "zeig loesung",
        "zeig die loesung", "zeige loesung", "zeige die loesung", "loesung zeigen", "loesung anzeigen",
        "die loesung zeigen", "die loesung anzeigen",
    ),
    "hu": (
        "mutasd", "mutasd meg", "mutat", "mutatas", "fedd fel", "forditsd meg", "forditsd meg a kartyat",
        "valasz megjelenitese", "valasz mutatasa", "valaszt mutat", "mutasd a valaszt",
        "mutasd meg a valaszt", "mutasd a valasz", "eredmeny megjelenitese", "eredmeny mutatasa",
        "eredmenyt mutat", "mutasd az eredmenyt", "mutasd meg az eredmenyt", "mutasd az eredmeny",
        "eredmenyek megjelenitese", "eredmenyek mutatasa", "eredmenyeket mutat", "mutasd az eredmenyeket",
        "mutasd meg az eredmenyeket", "mutasd az eredmenyek", "megoldas megjelenitese",
        "megoldas mutatasa", "mutasd a megoldast", "mutasd meg a megoldast", "fedd fel a valaszt",
    ),
    "pl": (
        "pokaz", "pokazac", "wyswietl", "odslon", "odkryj", "odwroc karte", "pokaz odpowiedz",
        "pokaz mi odpowiedz", "wyswietl odpowiedz", "odslon odpowiedz", "odkryj odpowiedz",
        "zobacz odpowiedz", "pokaz wynik", "pokaz mi wynik", "wyswietl wynik", "odslon wynik",
        "odkryj wynik", "zobacz wynik", "pokaz wyniki", "pokaz mi wyniki", "wyswietl wyniki",
        "odslon wyniki", "odkryj wyniki", "zobacz wyniki", "pokaz rozwiazanie", "wyswietl rozwiazanie",
        "odslon rozwiazanie", "odkryj rozwiazanie",
    ),
}

UNDO_PHRASES = {
    "it": (
        "annulla", "annullalo", "annullala", "annulla questo", "annulla questa", "annulla l azione",
        "annulla la risposta", "annulla la valutazione", "annulla ultima", "annulla l ultima",
        "annulla ultima azione", "annulla l ultima azione", "annulla ultima risposta",
        "annulla l ultima risposta", "annulla ultima valutazione", "annulla l ultima valutazione",
        "annulla l ultimo", "annulla l ultimo ripasso", "annulla l ultimo voto", "disfa", "revoca",
        "rimuovi l ultima valutazione", "togli l ultima valutazione",
    ),
    "es": (
        "deshacer", "deshaz", "deshazlo", "deshazla", "deshaz eso", "deshaz esto", "deshacer eso",
        "deshacer esto", "deshaz la accion", "deshacer la accion", "deshaz la ultima",
        "deshacer la ultima", "deshaz la ultima accion", "deshacer la ultima accion",
        "deshaz la ultima respuesta", "deshacer la ultima respuesta", "deshaz la ultima calificacion",
        "deshacer la ultima calificacion", "deshaz el ultimo repaso", "deshacer el ultimo repaso",
        "deshaz mi ultima respuesta", "deshacer mi ultima respuesta", "deshaz mi ultima calificacion",
        "deshacer mi ultima calificacion", "deshacer ultima accion", "deshacer ultima respuesta",
        "deshacer ultima calificacion", "revertir", "revertir la ultima respuesta",
        "revierte la ultima respuesta", "anular", "anula la ultima respuesta",
        "anular la ultima respuesta", "anula la ultima calificacion", "anular la ultima calificacion",
    ),
    "fr": (
        "annule", "annuler", "annule ca", "annuler ca", "annule le", "annule la", "annule l action",
        "annuler l action", "annule la reponse", "annuler la reponse", "annule la derniere",
        "annuler la derniere", "annule la derniere action", "annuler la derniere action",
        "annule la derniere reponse", "annuler la derniere reponse", "annule la derniere evaluation",
        "annuler la derniere evaluation", "annule la derniere note", "annuler la derniere note",
        "annule ma derniere reponse", "annuler ma derniere reponse", "annule le dernier",
        "annuler le dernier", "annule la derniere revision", "annuler la derniere revision", "defaire",
        "defais", "defais ca",
    ),
    "pt": (
        "desfaz", "desfaca", "desfazer", "desfaz isso", "desfazer isso", "desfaz aquilo",
        "desfazer aquilo", "desfaz a acao", "desfazer a acao", "desfaz a ultima", "desfazer a ultima",
        "desfaz a ultima acao", "desfazer a ultima acao", "desfaz a ultima resposta",
        "desfazer a ultima resposta", "desfaz a ultima avaliacao", "desfazer a ultima avaliacao",
        "desfaz a ultima revisao", "desfazer a ultima revisao", "desfaz minha ultima resposta",
        "desfazer minha ultima resposta", "desfaz a minha ultima resposta",
        "desfazer a minha ultima resposta", "desfaz o ultimo", "desfazer o ultimo",
        "desfaz o ultimo passo", "desfazer o ultimo passo", "anular", "anula a ultima resposta",
        "anular a ultima resposta", "anula a ultima avaliacao", "anular a ultima avaliacao", "reverter",
        "reverte a ultima resposta", "reverter a ultima resposta",
    ),
    "de": (
        "ruckgangig", "rueckgaengig", "ruckgangig machen", "rueckgaengig machen", "mach das ruckgangig",
        "mache das ruckgangig", "mach es ruckgangig", "das ruckgangig machen", "es ruckgangig machen",
        "mach das rueckgaengig", "mache das rueckgaengig", "mach es rueckgaengig",
        "mach die letzte antwort ruckgangig", "mach die letzte bewertung ruckgangig",
        "letzte antwort ruckgangig", "letzte antwort ruckgangig machen", "letzte bewertung ruckgangig",
        "letzte bewertung ruckgangig machen", "letzte aktion ruckgangig",
        "letzte aktion ruckgangig machen", "letzte wiederholung ruckgangig",
        "letzte wiederholung ruckgangig machen", "meine letzte antwort ruckgangig",
        "meine letzte antwort ruckgangig machen", "meine letzte bewertung ruckgangig",
        "meine letzte bewertung ruckgangig machen", "letzte antwort rueckgaengig",
        "letzte antwort rueckgaengig machen", "letzte bewertung rueckgaengig",
        "letzte bewertung rueckgaengig machen", "letzte aktion rueckgaengig",
        "letzte aktion rueckgaengig machen", "widerrufen", "zurucknehmen", "zuruecknehmen",
        "nimm das zuruck", "nimm die letzte antwort zuruck", "nimm die letzte bewertung zuruck",
        "nimm das zurueck", "nimm die letzte antwort zurueck", "nimm die letzte bewertung zurueck",
    ),
    "hu": (
        "visszavonas", "visszavon", "visszavonni", "vond vissza", "vonja vissza", "vonjuk vissza",
        "visszavonom", "vond vissza ezt", "vond vissza az utolsot", "vond vissza az utolso valaszt",
        "vond vissza az utolso ertekelest", "vond vissza az utolso muveletet",
        "vond vissza az utolso ismetlest", "visszavonom az utolso valaszt",
        "visszavonom az utolso ertekelest", "utolso visszavonasa", "utolso valasz visszavonasa",
        "utolso ertekeles visszavonasa", "utolso muvelet visszavonasa", "utolso ismetles visszavonasa",
    ),
    "pl": (
        "cofnij", "cofnac", "cofnij to", "cofnij akcje", "cofnij odpowiedz", "cofnij ocene",
        "cofnij ostatnia", "cofnij ostatnia akcje", "cofnij ostatnia odpowiedz", "cofnij ostatnia ocene",
        "cofnij ostatnia powtorke", "cofnij ostatni", "cofnij ostatni wybor",
        "cofnij moja ostatnia odpowiedz", "cofnij moja ostatnia ocene", "wycofaj", "wycofaj odpowiedz",
        "wycofaj ocene", "wycofaj ostatnia odpowiedz", "wycofaj ostatnia ocene",
        "anuluj ostatnia odpowiedz", "anuluj ostatnia ocene", "anuluj odpowiedz", "anuluj ocene",
    ),
}

SCOPE_MAP_QUESTION = {
    "en": ("question", "the question", "this question", "front", "the front"),
    "it": ("domanda", "la domanda", "questa domanda", "fronte", "il fronte"),
    "es": ("pregunta", "la pregunta", "esta pregunta", "frente", "el frente", "anverso", "el anverso"),
    "fr": ("cette question", "recto", "le recto", "question", "la question"),
    "pt": (
        "pergunta", "a pergunta", "esta pergunta", "essa pergunta", "questao", "a questao", "a frente",
        "frente",
    ),
    "de": ("frage", "die frage", "der frage", "diese frage", "vorderseite", "die vorderseite"),
    "hu": (
        "kerdes", "a kerdes", "a kerdest", "ez a kerdes", "ezt a kerdest", "kerdesre", "a kerdesre",
        "kerdesrol", "a kerdesrol", "elolap", "az elolap",
    ),
    "pl": (
        "pytanie", "pytania", "pytaniu", "to pytanie", "tego pytania", "przod", "przodu",
        "przednia strone",
    ),
}

SCOPE_MAP_ANSWER = {
    "en": ("answer", "the answer", "this answer", "back", "the back", "solution", "the solution"),
    "it": (
        "risposta", "la risposta", "questa risposta", "retro", "il retro", "soluzione", "la soluzione",
    ),
    "es": (
        "respuesta", "la respuesta", "esta respuesta", "reverso", "el reverso", "dorso", "el dorso",
        "solucion", "la solucion",
    ),
    "fr": ("reponse", "la reponse", "cette reponse", "verso", "le verso", "la solution", "solution"),
    "pt": (
        "resposta", "a resposta", "esta resposta", "essa resposta", "o verso", "solucao", "a solucao",
        "verso",
    ),
    "de": (
        "antwort", "die antwort", "der antwort", "diese antwort", "ruckseite", "rueckseite",
        "die ruckseite", "die rueckseite", "losung", "loesung", "die losung", "die loesung",
    ),
    "hu": (
        "valasz", "a valasz", "a valaszt", "ez a valasz", "ezt a valaszt", "valaszra", "a valaszra",
        "valaszrol", "a valaszrol", "hatlap", "a hatlap", "megoldas", "a megoldast",
    ),
    "pl": (
        "odpowiedz", "odpowiedzi", "te odpowiedz", "ta odpowiedz", "tej odpowiedzi", "tyl", "tylu",
        "tylna strone", "rozwiazanie", "rozwiazania",
    ),
}

SCOPE_MAP_BOTH = {
    "en": ("both", "both sides", "the whole card"),
    "it": ("entrambi", "entrambi i lati", "tutti e due", "tutta la carta"),
    "es": ("ambos", "ambos lados", "toda la tarjeta"),
    "fr": ("les deux", "les deux cotes", "toute la carte"),
    "pt": ("ambos os lados", "o cartao inteiro", "ambos"),
    "de": ("beide", "beide seiten", "die ganze karte"),
    "hu": ("mindket", "mindket oldal", "mindket oldalt", "az egesz kartya"),
    "pl": ("obie", "obie strony", "obu stron", "cala karte"),
}

SCOPE_MAP_SELECTION = {
    "en": ("selection", "the selection", "selected text", "the selected text", "this selection"),
    "it": (
        "selezione", "la selezione", "testo selezionato", "il testo selezionato", "testo evidenziato",
        "il testo evidenziato",
    ),
    "es": (
        "seleccion", "la seleccion", "texto seleccionado", "el texto seleccionado", "texto resaltado",
        "el texto resaltado",
    ),
    "fr": (
        "la selection", "texte selectionne", "le texte selectionne", "texte surligne", "le texte surligne",
        "selection",
    ),
    "pt": (
        "selecao", "a selecao", "texto selecionado", "o texto selecionado", "texto destacado",
        "o texto destacado",
    ),
    "de": (
        "auswahl", "die auswahl", "der auswahl", "markierten text", "markierter text",
        "den markierten text", "ausgewahlten text", "ausgewahlter text", "den ausgewahlten text",
        "ausgewaehlten text", "den ausgewaehlten text", "markierung", "die markierung",
    ),
    "hu": (
        "kijeloles", "a kijelolest", "kijelolt szoveg", "a kijelolt szoveg", "a kijelolt szoveget",
        "kijelolt resz", "a kijelolt reszt",
    ),
    "pl": (
        "zaznaczenie", "zaznaczenia", "zaznaczony tekst", "zaznaczonego tekstu", "wybrany tekst",
        "podswietlony tekst",
    ),
}

WEB_MARKERS = {
    "*": ("online", "on line", "web", "internet", "google"),
    "en": (
        "the web", "on web", "on the web", "the internet", "on internet", "on the internet",
        "in internet", "on google", "with google", "using google", "via google",
    ),
    "it": ("sul web", "nel web", "su internet", "in rete", "su google", "con google"),
    "es": ("en linea", "en internet", "en la web", "en google", "por internet", "con google"),
    "fr": ("en ligne", "sur internet", "sur le web", "sur google", "avec google"),
    "pt": ("na internet", "na web", "no google", "pela internet"),
    "de": ("im internet", "im web", "auf google", "mit google"),
    "hu": ("az interneten", "interneten", "a weben", "weben", "a googleben", "googleben"),
    "pl": ("w internecie", "w sieci", "w google", "przez google"),
}

SEARCH_VERBS = {
    "en": ("search", "look up", "look it up", "look this up", "find", "google"),
    "it": ("cerca", "cercalo", "cercala", "ricerca", "googla", "googlalo", "googlala"),
    "es": ("busca", "buscar", "buscalo", "buscala", "googlea", "googlealo", "googleala"),
    "fr": ("cherche", "chercher", "recherche", "rechercher"),
    "pt": (
        "pesquisa", "pesquise", "pesquisar", "busca", "busque", "buscar", "procura", "procure", "procurar",
    ),
    "de": (
        "such", "suche", "suchen", "schlag nach", "schlage nach", "nachschlagen", "recherchier",
        "recherchiere", "recherchieren", "googeln",
    ),
    "hu": (
        "keres", "keress", "keresd", "keresd meg", "keresd ki", "keress ra", "kereses", "guglizz ra",
        "guglizd ki", "guglizd meg",
    ),
    "pl": ("szukaj", "wyszukaj", "poszukaj", "przeszukaj", "sprawdz", "wygoogluj", "zgoogluj"),
}

ASK_VERBS = {
    "en": ("ask", "consult", "use", "send to"),
    "it": ("chiedi", "chiedere", "domanda", "domandare", "consulta", "usa", "usare"),
    "es": ("pregunta", "preguntar", "preguntale", "consulta", "consultar", "usa", "usar"),
    "fr": (
        "demande", "demander", "interroge", "interroger", "consulte", "consulter", "utilise", "utiliser",
    ),
    "pt": ("pergunta", "pergunte", "perguntar", "consulte", "consultar", "usa", "use", "usar"),
    "de": ("frag", "frage", "fragen", "fragen sie", "befrage", "nutze", "benutze"),
    "hu": ("kerdezd", "kerdezd meg", "kerdezz", "kerdezze", "hasznald"),
    "pl": ("zapytaj", "zapytaj sie", "spytaj", "pytaj", "zapytac", "uzyj"),
}

AI_SEARCH_CONNECTORS = {
    "en": ("using", "with", "via", "by", "through"),
    "it": ("usando", "con", "tramite", "via", "utilizzando", "attraverso"),
    "es": ("usando", "con", "mediante", "a traves de", "utilizando"),
    "fr": ("en utilisant", "avec", "via", "par", "grace a", "a l aide de"),
    "pt": (
        "usando", "com", "via", "pela", "pelo", "utilizando", "atraves de", "atraves da", "atraves do",
    ),
    "de": (
        "mit", "uber", "ueber", "per", "via", "mithilfe", "mithilfe von", "mithilfe der", "mithilfe des",
        "unter verwendung", "unter verwendung von", "unter verwendung der", "unter verwendung des",
    ),
    "pl": (
        "z", "ze", "uzywajac", "za pomoca", "przy uzyciu", "przy pomocy", "z uzyciem", "przez", "poprzez",
        "z wykorzystaniem", "korzystajac z",
    ),
}

FLAG_COLOR_WORDS_RED = {
    "en": ("red",),
    "it": ("rosso", "rossa", "rosse", "rossi"),
    "es": ("rojo", "roja", "rojos", "rojas"),
    "fr": ("rouge", "rouges"),
    "pt": ("vermelho", "vermelha", "vermelhos", "vermelhas"),
    "de": ("rot", "rote", "roten", "roter", "rotes"),
    "hu": ("piros", "pirosat", "pirosra", "voros", "voroset", "vorosre"),
    "pl": ("czerwony", "czerwona", "czerwone", "czerwonego", "czerwonej", "czerwono"),
}

FLAG_COLOR_WORDS_ORANGE = {
    "en": ("orange",),
    "it": ("arancione", "arancioni"),
    "es": ("naranja", "anaranjado", "anaranjada"),
    "fr": ("orange",),
    "pt": ("laranja",),
    "de": ("orange", "orangene", "orangenen", "orangener", "orangenes"),
    "hu": ("narancs", "narancsot", "narancsra", "narancssarga", "narancssargat", "narancssargara"),
    "pl": (
        "pomaranczowy", "pomaranczowa", "pomaranczowe", "pomaranczowego", "pomaranczowej", "pomaranczowo",
    ),
}

FLAG_COLOR_WORDS_GREEN = {
    "en": ("green",),
    "it": ("verde", "verdi"),
    "es": ("verde", "verdes"),
    "fr": ("vert", "verte", "verts", "vertes"),
    "pt": ("verde", "verdes"),
    "de": (
        "grun", "grune", "grunen", "gruner", "grunes", "gruen", "gruene", "gruenen", "gruener", "gruenes",
    ),
    "hu": ("zold", "zoldet", "zoldre"),
    "pl": ("zielony", "zielona", "zielone", "zielonego", "zielonej", "zielono"),
}

FLAG_COLOR_WORDS_BLUE = {
    "en": ("blue",),
    "it": ("blu", "azzurro", "azzurra"),
    "es": ("azul", "azules"),
    "fr": ("bleu", "bleue", "bleus", "bleues"),
    "pt": ("azul", "azuis"),
    "de": ("blau", "blaue", "blauen", "blauer", "blaues"),
    "hu": ("kek", "keket", "kekre"),
    "pl": ("niebieski", "niebieska", "niebieskie", "niebieskiego", "niebieskiej", "niebiesko"),
}

FLAG_COLOR_WORDS_PINK = {
    "en": ("pink",),
    "it": ("rosa",),
    "es": ("rosa", "rosado", "rosada"),
    "fr": ("rose", "roses"),
    "pt": ("rosa", "cor de rosa"),
    "de": ("pink", "pinke", "pinken", "pinker", "pinkes", "rosa", "rosane", "rosanen"),
    "hu": ("rozsaszin", "rozsaszint", "rozsaszinre", "pink", "pinket", "pinkre"),
    "pl": ("rozowy", "rozowa", "rozowe", "rozowego", "rozowej", "rozowo"),
}

FLAG_COLOR_WORDS_TURQUOISE = {
    "en": ("turquoise", "cyan", "teal"),
    "it": ("turchese", "turchesi", "ciano"),
    "es": ("turquesa", "cian"),
    "fr": ("turquoise", "cyan"),
    "pt": ("turquesa", "ciano"),
    "de": (
        "turkis", "turkise", "turkisen", "turkiser", "turkises", "tuerkis", "tuerkise", "tuerkisen",
        "tuerkiser", "tuerkises", "cyan",
    ),
    "hu": ("turkiz", "turkizt", "turkizre", "turkizkek", "turkizkeket", "turkizkekre", "cian"),
    "pl": (
        "turkusowy", "turkusowa", "turkusowe", "turkusowego", "turkusowej", "turkusowo", "cyjanowy",
        "cyjanowa", "cyjanowe",
    ),
}

FLAG_COLOR_WORDS_PURPLE = {
    "en": ("purple", "violet"),
    "it": ("viola", "porpora", "violetto"),
    "es": ("morado", "morada", "purpura", "violeta"),
    "fr": ("violet", "violette", "violets", "violettes", "pourpre"),
    "pt": ("roxo", "roxa", "purpura", "violeta"),
    "de": (
        "lila", "lilane", "lilanen", "violett", "violette", "violetten", "violetter", "violettes",
        "purpur",
    ),
    "hu": ("lila", "lilat", "lilara", "bibor"),
    "pl": (
        "fioletowy", "fioletowa", "fioletowe", "fioletowego", "fioletowej", "fioletowo", "purpurowy",
        "purpurowa", "purpurowe",
    ),
}

FLAG_NOUNS = {
    "en": ("flag", "flags"),
    "it": ("bandiera", "bandierina", "bandiere", "bandierine"),
    "es": ("bandera", "banderita", "banderas", "banderitas"),
    "fr": ("drapeau", "drapeaux"),
    "pt": ("bandeira", "bandeirinha", "bandeiras", "bandeirinhas"),
    "de": ("flagge", "fahne", "flaggen", "fahnen"),
    "hu": (
        "zaszlo", "zaszlot", "zaszlok", "zaszlokat", "zaszlonak", "zaszloval", "jelzo", "jelzot", "jelzok",
        "jelzoket", "flaget", "flageket",
    ),
    "pl": ("flaga", "flage", "flagi", "flag"),
}

CARD_TARGET_NOUNS = {
    "*": ("flashcard", "flashcards"),
    "en": ("card", "cards"),
    "it": ("carta", "carte", "scheda", "schede"),
    "es": ("tarjeta", "tarjetas", "carta", "cartas"),
    "fr": ("carte", "cartes"),
    "pt": ("cartao", "cartoes", "carta", "cartas"),
    "de": ("karte", "karten", "lernkarte", "lernkarten", "karteikarte", "karteikarten"),
    "hu": (
        "kartya", "kartyat", "kartyak", "kartyakat", "kartyarol", "kartyakrol", "tanulokartya",
        "tanulokartyat", "tanulokartyak", "tanulokartyakat", "tanulokartyarol", "flashcardot",
        "flashcardok", "flashcardokat", "flashcardrol", "flashcardokrol",
    ),
    "pl": ("karta", "karte", "karty", "fiszka", "fiszke", "fiszki"),
}

TARGET_DETS = {
    "en": ("the", "this", "these", "that", "those", "a", "an", "its", "current", "the current"),
    "it": (
        "il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "questo", "questa", "questi",
        "queste", "attuale", "l attuale",
    ),
    "es": (
        "el", "la", "los", "las", "un", "una", "este", "esta", "estos", "estas", "ese", "esa", "actual",
        "la actual",
    ),
    "fr": ("le", "la", "les", "l", "un", "une", "ce", "cet", "cette", "ces", "actuelle", "actuel"),
    "pt": (
        "o", "a", "os", "as", "um", "uma", "este", "esta", "estes", "estas", "esse", "essa", "esses",
        "essas", "atual",
    ),
    "de": (
        "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer", "diese",
        "diesen", "dieser", "dieses", "aktuelle", "aktuellen",
    ),
    "hu": (
        "a", "az", "egy", "ez", "ez a", "ez az", "ezt", "ezt a", "ezt az", "ezeket", "ezeket a",
        "ezeket az", "jelenlegi",
    ),
    "pl": ("ta", "te", "ten", "to", "tych", "tym", "biezaca", "aktualna"),
}

FLAG_SET_VERBS = {
    "en": ("flag", "add", "set", "put", "apply", "give", "mark"),
    "it": (
        "metti", "aggiungi", "imposta", "applica", "assegna", "segna", "contrassegna", "marca", "flagga",
    ),
    "es": (
        "pon", "poner", "agrega", "agregar", "anade", "anadir", "coloca", "colocar", "establece",
        "establecer", "fija", "fijar", "aplica", "aplicar", "marca", "marcar", "etiqueta", "etiquetar",
    ),
    "fr": (
        "ajoute", "ajouter", "mets", "mettre", "definis", "definir", "applique", "appliquer", "place",
        "placer", "signale", "signaler", "marque", "marquer",
    ),
    "pt": (
        "adiciona", "adicione", "adicionar", "coloca", "coloque", "colocar", "poe", "por", "aplica",
        "aplique", "aplicar", "define", "defina", "definir", "marca", "marque", "marcar",
    ),
    "de": (
        "setze", "setz", "setzen", "fuge", "fug", "hinzufugen", "hinzufuegen", "mache", "mach", "markiere",
        "markier", "markieren", "flagge", "gib",
    ),
    "hu": (
        "adj", "add", "tegyel", "tedd", "allits", "allitsd", "allitsd be", "jelold", "jelold meg",
        "add hozza", "add hozza a",
    ),
    "pl": ("dodaj", "ustaw", "zaloz", "daj", "naloz", "wlacz", "oflaguj", "oznacz", "zaznacz"),
}

FLAG_REMOVE_VERBS = {
    "en": ("remove", "clear", "delete", "unflag"),
    "it": ("rimuovi", "togli", "elimina", "cancella", "leva"),
    "es": (
        "quita", "quitar", "elimina", "eliminar", "borra", "borrar", "remueve", "remover", "saca", "sacar",
    ),
    "fr": ("supprime", "supprimer", "retire", "retirer", "enleve", "enlever", "efface", "effacer"),
    "pt": (
        "remove", "remova", "remover", "tira", "tire", "tirar", "apaga", "apague", "apagar", "limpa",
        "limpe", "limpar", "exclui", "exclua", "excluir",
    ),
    "de": (
        "entferne", "entfern", "entfernen", "losche", "losch", "loschen", "loesche", "loesch", "loeschen",
        "nimm",
    ),
    "hu": ("tavolitsd el", "tavolitsd", "torold", "vedd le", "szedd le", "szuntesd meg"),
    "pl": ("usun", "zdejmij", "skasuj", "wyczysc", "odznacz"),
}

FLAG_TOGGLE_VERBS = {
    "en": ("toggle", "switch"),
    "it": ("attiva o disattiva", "cambia", "inverti", "commuta", "alterna", "toggle"),
    "es": ("alterna", "alternar", "activa o desactiva", "conmuta", "conmutar", "cambia", "cambiar"),
    "fr": ("bascule", "basculer", "active ou desactive", "inverse", "inverser", "permute", "permuter"),
    "pt": (
        "alterna", "alterne", "alternar", "ativa ou desativa", "ative ou desative", "inverte", "inverta",
    ),
    "de": ("schalte", "schalt", "umschalten", "wechsle", "wechsel"),
    "hu": ("kapcsold at", "kapcsold", "valts", "valtsd", "valtsd at"),
    "pl": ("przelacz", "przelaczyc", "zmien"),
}

BURY_VERBS = {
    "en": ("bury",),
    "it": (
        "seppellisci", "seppellire", "nascondi", "nascondere", "rimanda", "rimandare", "metti da parte",
    ),
    "es": ("entierra", "enterrar", "oculta", "ocultar", "esconde", "esconder", "pospon", "posponer"),
    "fr": ("enfouis", "enfouir", "enterre", "enterrer", "cache", "cacher", "masque", "masquer"),
    "pt": (
        "enterra", "enterre", "enterrar", "esconde", "esconda", "esconder", "oculta", "oculte", "ocultar",
        "adia", "adie", "adiar",
    ),
    "de": ("vergrabe", "vergrab", "vergraben", "verstecke", "versteck"),
    "hu": ("temesd el", "temesd", "eltemet", "rejtsd el", "elrejt", "tedd felre", "halaszd el"),
    "pl": ("zakop", "zakopac", "ukryj", "schowaj", "odloz"),
}

MARK_VERBS = {
    "en": ("mark",),
    "it": ("segna", "segnala", "contrassegna", "marca"),
    "es": ("marca", "marcar", "senala", "senalar"),
    "fr": ("marque", "marquer"),
    "pt": ("marca", "marque", "marcar"),
    "de": ("markiere", "markier", "markieren"),
    "hu": ("jelold meg", "jelold", "megjelol", "megjelolni"),
    "pl": ("oznacz", "zaznacz", "oznaczyc", "zaznaczyc"),
}

UNMARK_VERBS = {
    "en": ("unmark",),
    "it": (
        "smarca", "deseleziona", "togli il segno", "rimuovi il segno", "togli il contrassegno",
        "rimuovi il contrassegno", "togli la marca",
    ),
    "es": ("desmarca", "desmarcar", "quita la marca", "quitar la marca"),
    "fr": ("demarque", "demarquer", "retire le marquage", "enleve le marquage"),
    "pt": ("desmarca", "desmarque", "desmarcar", "tira a marca", "remover a marca"),
    "de": ("entmarkiere", "entmarkier", "entmarkieren", "demarkiere", "markierung entfernen"),
    "hu": ("jeloles torlese", "jeloles eltavolitasa", "vedd le a jelolest", "tavolitsd el a jelolest"),
    "pl": ("odznacz", "odznaczyc", "usun oznaczenie"),
}

GENERIC_AI_TARGETS = {
    "*": ("ai", "a i", "llm", "l l m", "lm", "l m", "chatbot", "chat bot"),
    "en": ("assistant",),
    "it": ("ia", "i a", "intelligenza artificiale", "modello linguistico"),
    "es": ("ia", "i a", "inteligencia artificial", "modelo de lenguaje"),
    "fr": ("ia", "i a", "assistant", "intelligence artificielle", "modele de langage"),
    "pt": ("ia", "i a", "inteligencia artificial", "modelo de linguagem"),
    "de": (
        "ki", "k i", "kunstliche intelligenz", "kuenstliche intelligenz", "kunstlicher intelligenz",
        "kuenstlicher intelligenz", "kunstlichen intelligenz", "kuenstlichen intelligenz", "sprachmodell",
    ),
    "hu": (
        "mi", "m i", "mesterseges intelligencia", "mesterseges intelligenciat",
        "mesterseges intelligenciaval", "nyelvi modell", "nyelvi modellt", "nyelvi modellel",
    ),
    "pl": (
        "sztuczna inteligencja", "sztuczna inteligencje", "sztucznej inteligencji", "model jezykowy",
        "modelu jezykowego", "modelem jezykowym", "llm a", "llma", "lm a", "lma",
    ),
}

POLITE_PHRASES = {
    "en": ("please",),
    "it": ("per favore", "per piacere", "gentilmente"),
    "es": ("por favor",),
    "fr": ("s il vous plait", "s il te plait", "svp"),
    "pt": ("por favor", "por gentileza"),
    "de": ("bitte",),
    "hu": ("kerlek", "legy szives", "legyszives", "kerem"),
    "pl": ("prosze",),
}

ONLY_TAILS = {
    "en": ("only",),
    "it": ("solo", "solamente"),
    "es": ("solo", "solamente"),
    "fr": ("seulement", "uniquement"),
    "pt": ("somente", "apenas"),
    "de": ("nur",),
    "hu": ("csak",),
    "pl": ("tylko",),
}

SCOPE_CONNECTORS = {
    "en": ("about", "for", "of", "on"),
    "it": (
        "riguardo a", "riguardo", "sulla", "sul", "sullo", "sui", "sugli", "sulle", "su", "della", "del",
        "dello", "per", "di",
    ),
    "es": ("sobre", "acerca de", "por", "para", "de", "del"),
    "fr": ("a propos de", "sur", "pour", "de"),
    "pt": ("sobre", "por", "para", "de", "a respeito de"),
    "de": ("uber", "ueber", "nach", "nach der", "nach dem", "zu", "zur", "zum", "fur", "fuer"),
    "hu": ("a", "az"),
    "pl": ("o", "na temat"),
}

CARD_REFS = {
    "en": ("it", "this", "that", "card", "the card", "this card"),
    "it": ("questo", "questa", "carta", "la carta", "questa carta"),
    "es": ("esto", "esta", "tarjeta", "la tarjeta", "esta tarjeta"),
    "fr": ("ca", "ceci", "la carte", "cette carte"),
    "pt": ("isso", "isto", "cartao", "o cartao", "este cartao", "esse cartao"),
    "de": ("das", "es", "dies", "karte", "die karte", "diese karte"),
    "hu": ("ezt", "ez", "a kartya", "a kartyat", "ezt a kartyat"),
    "pl": ("to", "karte", "ta karte", "te karte", "tej karty"),
}

STANDALONE_SEARCH = {
    "en": (
        "search", "web search", "online search", "internet search", "search it", "search this",
        "search card", "search the card", "search this card", "look up", "look it up", "look this up",
        "google", "google it", "google this",
    ),
    "it": (
        "cerca", "cercalo", "cercala", "ricerca", "ricerca web", "ricerca online", "ricerca su internet",
        "ricerca in rete", "googla", "googlalo", "googlala",
    ),
    "es": (
        "busca", "buscar", "buscalo", "buscala", "busqueda web", "busqueda online", "busqueda en linea",
        "busqueda en internet", "googlea", "googlealo", "googleala",
    ),
    "fr": (
        "cherche", "chercher", "recherche", "rechercher", "recherche web", "recherche en ligne",
        "recherche online", "recherche sur internet", "recherche google",
    ),
    "pt": (
        "pesquisa", "pesquise", "pesquisar", "pesquisa web", "busca web", "procura", "procure", "procurar",
        "busca", "buscar",
    ),
    "de": (
        "such", "suche", "suchen", "websuche", "web suche", "onlinesuche", "online suche", "google suche",
        "googeln", "nachschlagen", "online nachschlagen", "online suchen", "online recherchieren",
    ),
    "hu": (
        "kereses", "keress", "keresd", "keresd meg", "keress ra", "online kereses", "internetes kereses",
        "webes kereses", "guglizz ra", "guglizd ki", "guglizd meg",
    ),
    "pl": (
        "szukaj", "wyszukaj", "poszukaj", "wyszukiwanie online", "wyszukiwanie w internecie",
        "wyszukiwanie w sieci", "wygoogluj", "wygoogluj to", "zgoogluj", "zgoogluj to",
    ),
}

SEARCH_PREFIXES = {
    "en": ("web search", "online search", "internet search"),
    "it": ("ricerca online", "ricerca sul web", "ricerca su internet"),
    "es": ("busqueda online", "busqueda en linea", "busqueda en internet"),
    "fr": ("recherche en ligne", "recherche online", "recherche sur internet"),
    "pt": ("pesquisa online", "pesquisa na internet"),
    "de": ("online suche", "onlinesuche", "websuche"),
    "hu": ("online kereses", "internetes kereses", "webes kereses"),
    "pl": ("wyszukiwanie online", "wyszukiwanie w internecie", "wyszukiwanie w sieci"),
}

ASK_VERBS_FINAL = {
    "de": ("fragen", "frag", "befragen"),
    "hu": ("kerdezd", "kerdezd meg", "kerdezz"),
}

SEARCH_VERBS_FINAL = {
    "de": ("suchen", "such", "suche", "recherchieren", "nachschlagen"),
    "hu": ("kereses", "keress", "keresd", "keresd meg"),
}

TARGET_PREFIXES = {
    "en": ("the", "a", "an", "to"),
    "it": ("all", "al", "alla", "allo", "a", "l", "la", "lo", "il", "un", "una", "d"),
    "es": ("a", "al", "a la", "la", "el", "un", "una"),
    "fr": ("a", "a l", "l", "la", "au", "le", "aux", "un", "une", "d", "des"),
    "pt": ("a", "ao", "aos", "o", "os", "as", "para", "para a", "para o", "pra", "pro"),
    "de": (
        "die", "der", "das", "dem", "den", "ein", "eine", "einem", "einer", "von", "von der", "von dem",
        "des",
    ),
    "hu": ("a", "az"),
}

NOTE_TARGET_NOUNS = {
    "en": ("note", "notes"),
    "it": ("nota", "note"),
    "es": ("nota", "notas"),
    "fr": ("note", "notes"),
    "pt": ("nota", "notas"),
    "de": ("notiz", "notizen"),
    "hu": ("jegyzet", "jegyzetet", "jegyzetek", "jegyzeteket", "jegyzetrol", "jegyzetekrol"),
    "pl": ("notatka", "notatke", "notatki"),
}

CARD_TARGET_PRONOUNS = {
    "en": ("it", "this", "these", "this one", "that"),
    "it": ("questo", "questa", "questi", "queste"),
    "es": ("esto", "esta", "estas"),
    "fr": ("ca", "ceci"),
    "pt": ("isso", "isto"),
    "de": ("das", "es"),
    "hu": ("ezt", "ezeket"),
    "pl": ("to",),
}

LOC_PREPS = {
    "en": ("to", "on", "from", "for", "of"),
    "it": ("a", "al", "alla", "su", "sulla", "sul", "da", "dalla", "dal"),
    "es": ("a", "al", "en", "de", "del"),
    "fr": ("a", "sur", "de", "du"),
    "pt": ("a", "no", "na", "do", "da", "em", "para", "de"),
    "de": ("auf", "an", "von", "zu", "zur", "zum", "fur", "fuer"),
    "pl": ("na", "do", "z", "ze"),
}

AS_PREPS = {
    "en": ("as", "in", "with"),
    "it": ("di", "con", "come", "in"),
    "es": ("de", "en", "con"),
    "fr": ("de", "en", "avec"),
    "pt": ("de", "com"),
    "de": ("als", "mit", "in", "auf"),
    "pl": ("na", "jako", "z"),
}

ALL_FLAGS = {
    "en": ("all", "the all", "all the"),
    "it": ("tutte",),
    "es": ("todas",),
    "fr": ("tous",),
    "pt": ("todas",),
    "de": ("alle",),
    "hu": ("osszes", "minden"),
    "pl": ("wszystkie",),
}

SET_END = {
    "de": ("hinzu", "an"),
    "hu": ("hozza", "be"),
}

REMOVE_END = {
    "de": ("weg", "ab", "entfernen", "loschen", "loeschen"),
}

TOGGLE_END = {
    "de": ("um", "an", "aus"),
    "hu": ("at",),
}

SET_FINAL = {
    "de": ("hinzufugen", "hinzufuegen", "setzen", "anbringen", "aktivieren"),
    "hu": ("hozzaadasa", "hozzaad", "beallitasa", "beallit", "ra"),
}

REMOVE_FINAL = {
    "de": ("entfernen", "loschen", "loeschen", "wegnehmen"),
    "hu": ("eltavolitasa", "torlese", "eltavolit", "torol", "vedd le", "szedd le"),
}

TOGGLE_FINAL = {
    "de": ("umschalten",),
    "hu": ("kapcsolasa", "atkapcsolasa", "valtas", "kapcsold at"),
}

BURY_FINAL = {
    "de": ("zuruckstellen", "zurueckstellen", "vergraben"),
    "hu": ("eltemetese", "eltemetni", "elhalasztasa"),
    "pl": ("zakop", "zakopac"),
}

MARK_FINAL = {
    "de": ("markieren",),
    "hu": ("megjelolese", "megjelolni", "jelold meg", "jelold"),
    "pl": ("oznacz", "zaznacz"),
}

UNMARK_FINAL = {
    "de": ("entmarkieren", "demarkieren"),
    "pl": ("odznacz",),
}

DECK_CANCEL = {
    "en": (
        "no", "nope", "nah", "cancel", "dismiss", "never mind", "nevermind", "forget it", "forget about it",
        "forget about the deck", "forget the deck", "skip it", "leave it", "no thanks", "no thank you",
        "don t open it", "do not open it", "don t open any deck", "do not open any deck", "stop looking",
        "stop looking for a deck", "close the menu", "close the deck menu", "close deck menu",
        "none of these", "none of them", "none of those",
    ),
    "it": ("lascia stare", "dimentica", "lasciamo perdere", "annulla", "no"),
    "es": ("olvidalo", "dejalo", "cancelar", "no"),
    "fr": ("laisse tomber", "annuler", "non"),
    "de": ("vergiss es", "abbrechen", "nein"),
    "pt": ("nao", "esquece", "deixa pra la", "cancelar"),
    "ru": ("нет", "отмена"),
    "ja": ("いいえ", "やめて"),
    "zh": ("取消", "不用了"),
    "ko": ("아니", "아니요", "취소"),
    "hu": ("nem", "megse"),
    "pl": ("nie", "anuluj"),
}

DECK_CONFIRM = {
    "en": (
        "yes", "yeah", "yep", "yup", "aye", "sure", "sure thing", "ok", "okay", "alright", "all right",
        "fine", "great", "good", "perfect", "sounds good", "sounds great", "sounds right", "sounds fine",
        "looks good", "that works", "this works", "works for me", "it works", "that s fine", "that s great",
        "that s good", "that s right", "that s the one", "that is the one", "this is the one", "this one",
        "that one", "go ahead", "go for it", "do it", "let s do it", "let s do that", "let s go", "proceed",
        "open it", "open that", "open that one", "open this", "open this one", "study it", "study that",
        "study this", "confirm", "confirmed", "correct", "right", "exact", "exactly", "absolutely",
        "definitely", "of course", "by all means", "for sure", "enter",
    ),
    "it": (
        "si", "va bene", "bene", "perfetto", "certo", "vai", "vai avanti", "procedi", "procediamo", "aprilo",
        "aprila", "apri questo", "apri quello", "quello", "questa", "questo", "esatto", "giusto",
        "d accordo", "daccordo", "ottimo", "benissimo", "andiamo", "funziona", "mi va bene",
    ),
    "es": (
        "vale", "claro", "perfecto", "adelante", "abrelo", "abrela", "de acuerdo", "eso funciona",
        "me sirve", "me va bien", "bueno", "listo", "vamos", "ese", "esa", "correcto", "exacto",
        "por supuesto", "si",
    ),
    "fr": (
        "oui", "ouais", "parfait", "vas y", "allons y", "ouvre le", "ouvre la", "c est bon", "ca marche",
        "tres bien", "exactement", "bien sur", "on y va", "celui la", "celle la",
    ),
    "de": (
        "ja", "klar", "gut", "perfekt", "in ordnung", "passt", "passts", "das passt", "mach das", "mach es",
        "machs", "los", "weiter", "offne es", "offne das", "genau", "richtig", "gerne", "alles klar",
        "einverstanden",
    ),
    "pt": (
        "sim", "perfeito", "pode abrir", "abre", "tudo bem", "esta bom", "beleza", "isso", "isso mesmo",
        "exato", "combinado", "pode ser", "bom",
    ),
    "nl": ("prima", "goed", "akkoord", "doe maar", "ja"),
    "pl": ("tak", "dobrze", "swietnie"),
    "ru": ("да", "хорошо", "давай", "конечно", "открой", "открывай"),
    "tr": ("tamam", "evet", "olur", "peki", "harika"),
    "sv": ("bra", "absolut", "javisst", "ja"),
    "zh": ("好", "好的", "是的", "可以", "行", "没问题", "打开"),
    "ja": ("はい", "いいよ", "お願いします", "開いて", "了解"),
    "ko": ("네", "예", "좋아", "좋아요", "열어", "그래"),
    "ar": ("نعم", "حسنا", "موافق", "افتح"),
    "hi": ("हां", "हाँ", "ठीक है", "चलो", "खोलो"),
    "hu": ("igen", "rendben", "jo"),
}

DECK_PREVIOUS = {
    "en": (
        "previous", "open the previous deck", "open previous deck", "previous deck", "go back to the deck",
        "return to the deck", "back to the deck", "go back to the previous deck",
        "back to the previous deck", "return to the previous deck", "open the last deck", "reopen the deck",
        "go back", "back to decks", "back to the decks", "back to the deck list", "return to decks",
        "return to the deck list", "show the deck list", "go back to the list", "return to the list",
        "list of decks",
    ),
    "it": ("torna al mazzo", "torna ai mazzi"),
    "es": ("volver al mazo",),
    "fr": ("retour au paquet",),
    "de": ("zuruck zum stapel",),
    "pt": ("voltar ao baralho",),
    "hu": ("elozo pakli",),
    "pl": ("poprzednia talia",),
}

DECK_OPEN = {
    "en": ("open the deck", "open deck"),
    "it": ("apri il mazzo",),
    "es": ("abre el mazo",),
    "fr": ("ouvre le paquet",),
    "pt": ("abra o baralho",),
    "de": ("offne den stapel",),
    "hu": ("nyisd meg a paklit",),
    "pl": ("otworz talie",),
}

DECK_MORE = {
    "en": (
        "more", "next", "search more", "search this more", "keep searching", "search again",
        "try searching again", "try again", "show more", "show more decks", "show more options",
        "other decks", "other options", "different decks", "different options", "more decks", "more options",
        "not these", "not those", "not them", "not what i meant",
        "this is not the deck", "this is not the right deck", "this is not the document",
        "that s not the deck", "that s not the right deck", "that s not the one", "not the right one",
        "these are not the decks",
    ),
    "it": ("altri mazzi", "mostra altri mazzi"),
    "es": ("mas mazos",),
    "fr": ("plus de paquets",),
    "pt": ("mais baralhos",),
    "de": ("mehr stapel",),
    "hu": ("tovabbi paklik",),
    "pl": ("wiecej talii",),
}

DECK_NUMBERS = {
    "en": ("one two three four five six seven eight nine ten", "first second third fourth fifth sixth seventh eighth ninth tenth",
           "1st 2nd 3rd 4th 5th 6th 7th 8th 9th 10th"),
    "it": ("uno due tre quattro cinque", "primo secondo terzo quarto quinto", "prima seconda terza quarta quinta"),
    "es": ("uno dos tres cuatro cinco", "primero segundo tercero cuarto quinto", "primera segunda tercera cuarta quinta"),
    "fr": ("un deux trois quatre cinq", "premier deuxieme troisieme quatrieme cinquieme", "premiere"),
    "pt": ("um dois tres quatro cinco", "primeiro segundo terceiro quarto quinto", "primeira segunda terceira quarta quinta"),
    "de": ("eins zwei drei vier funf", "erste zweite dritte vierte funfte"),
    "hu": ("egy ketto harom negy ot", "elso masodik harmadik negyedik otodik"),
    "pl": ("jeden dwa trzy cztery piec", "pierwsza druga trzecia czwarta piata", "pierwszy drugi trzeci czwarty piaty"),
}

DECK_FILLERS = {
    "en": ("ok", "okay", "yeah", "yes", "yep", "sure", "well", "um", "uh", "alright",
           "all right", "please", "actually", "sorry", "no thanks"),
    "it": ("si",), "es": ("si",), "de": ("ja",), "fr": ("oui",), "pt": ("sim",),
}

DECK_NOUNS = {
    "en": ("one", "option", "choice", "deck", "item", "entry"),
    "it": ("opzione", "mazzo"), "es": ("opcion", "mazo"), "fr": ("option", "paquet"),
    "pt": ("opcao", "baralho"), "de": ("option", "stapel"), "hu": ("lehetoseg", "pakli"),
    "pl": ("opcja", "talia"),
}

INTERRUPT = {
    "en": ("stop", "stop talking", "cancel"),
    "it": ("fermati", "smetti di parlare"),
    "es": ("detente", "deja de hablar"),
    "fr": ("arrete", "arrete de parler"),
    "pt": ("pare", "pare de falar"),
    "de": ("stopp", "hor auf zu sprechen"),
    "hu": ("allj", "hagyd abba"),
    "pl": ("zatrzymaj sie", "przestan mowic"),
}

BROWSER_CLOSE = {
    "en": ("close browser", "close side browser", "close side panel", "close panel",
           "close the browser", "close the side browser", "close the side panel", "close the panel"),
    "it": ("chiudi browser", "chiudi pannello laterale", "chiudi pannello",
           "chiudi il browser", "chiudi il pannello laterale", "chiudi il pannello"),
    "es": ("cierra navegador", "cierra panel lateral", "cierra panel",
           "cierra el navegador", "cierra el panel lateral", "cierra el panel"),
    "fr": ("ferme le navigateur", "ferme le panneau latéral", "ferme le panneau",
           "fermer le navigateur", "fermer le panneau latéral", "fermer le panneau"),
    "pt": ("feche o navegador", "feche o painel lateral", "feche o painel",
           "fecha o navegador", "fecha o painel lateral", "fecha o painel"),
    "de": ("Browser schließen", "Seitenleiste schließen", "Seitenpanel schließen", "Panel schließen",
           "schließe den Browser", "schließe die Seitenleiste", "schließe das Seitenpanel", "schließe das Panel"),
    "hu": ("zárd be a böngészőt", "zárd be az oldalsávot", "zárd be az oldalpanelt", "zárd be a panelt"),
    "pl": ("zamknij przeglądarkę", "zamknij panel boczny", "zamknij panel"),
}

# Up/down wording followed by study-page and side-browser templates.
SCROLL_PHRASES = {
    "en": (("up", "down"), ("scroll {}",),
           ("scroll browser {}", "scroll the browser {}", "scroll side browser {}", "scroll the side browser {}")),
    "it": (("su", "giù"), ("scorri {}", "scorri in {}"),
           ("scorri il browser {}", "scorri il browser in {}", "scorri nel browser {}", "scorri nel browser in {}", "scorri {} nel browser", "scorri browser {}")),
    "es": (("arriba", "abajo"), ("desplázate hacia {}", "desplázate {}"),
           ("desplázate hacia {} en el navegador", "desplázate en el navegador hacia {}")),
    "fr": (("le haut", "le bas"), ("fais défiler vers {}", "défile vers {}"),
           ("fais défiler le navigateur vers {}", "fais défiler vers {} dans le navigateur")),
    "pt": (("cima", "baixo"), ("role para {}", "role a página para {}", "rola para {}"),
           ("role o navegador para {}", "role para {} no navegador", "rola para {} no navegador")),
    "de": (("oben", "unten"), ("scroll nach {}", "scrolle nach {}"),
           ("scroll im Browser nach {}", "scrolle im Browser nach {}", "scroll den Browser nach {}")),
    "hu": (("fel", "le"), ("görgess {}",),
           ("görgess {} a böngészőben", "görgess a böngészőben {}")),
    "pl": (("w górę", "w dół"), ("przewiń {}",),
           ("przewiń {} w przeglądarce", "przewiń w przeglądarce {}", "przewiń przeglądarkę {}")),
}

REPLAY_AUDIO = {
    "it": ("riproduci audio", "riproduci l audio", "riproduci di nuovo l audio"),
    "es": ("repetir audio", "repite el audio"),
    "fr": ("reecouter l audio", "reecoute l audio"),
    "pt": ("repetir audio", "repita o audio"),
    "de": ("audio wiederholen", "audio abspielen"),
    "hu": ("hang ujrajatszasa",),
    "pl": ("odtworz ponownie", "odtworz dzwiek"),
}

PAUSE_AUDIO = {
    "it": ("pausa audio", "metti in pausa l audio"),
    "es": ("pausar audio", "pausa el audio"),
    "fr": ("mettre l audio en pause", "mets l audio en pause"),
    "pt": ("pausar audio", "pause o audio"),
    "de": ("audio pausieren",),
    "hu": ("hang szuneteltetese",),
    "pl": ("wstrzymaj dzwiek",),
}

RESUME_AUDIO = {
    "it": ("riprendi l audio",), "es": ("reanuda el audio",), "fr": ("reprends l audio",),
    "pt": ("retome o audio",), "de": ("audio fortsetzen",), "hu": ("hang folytatasa",),
    "pl": ("wznow dzwiek",),
}
