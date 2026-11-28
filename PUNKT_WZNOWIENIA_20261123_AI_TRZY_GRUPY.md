# KI — punkt wznowienia na 24.11.2026

Zapis 23.11.2026. Jutro: sprawdzenie działania, potrzebne poprawki, następnie commit i push. Dzisiaj bez commita/pusha.

## Potwierdzone przez wyniki użytkownika z VPS
- fix_ai_time_contract_vps_20261123.py: wdrożony, restart active. Normalizacja sprzeczności UNESTIMATED/TB_TECHNICAL dla nieaktywnych werdyktów, zachowanie oryginału i adnotacji; ochrona odzysku.
- Odzysk: odczyt diagnostyczny wykazał 27 odpowiedzi możliwych do odzyskania (25 WAIT, 1 WATCHING, 1 REJECT) oraz 3 nadal niepoprawne. Potwierdzony tylko częściowy wynik runtime: RECOVERED 3, RECOVERY_REJECTED 1. Sprawdzić końcowy wynik.
- fix_final_validation_vps_20261123.py: wdrożony 21:54 UTC; kopie ai_assessment.py, prompt_policy.py, final_company_review.py. Usunięcie sztywnej liczby zdań w nowej ścieżce, zachowanie kontroli treści; korekta wymagań opisu wstępnych potwierdzeń.
- fix_ai_three_groups_vps_20261123_r2.py: wdrożony 22:01 UTC; kopie radar_ai.py, KI.py, large_movement.py, final_company_review.py, selected_opportunities.py. Automatyczne AI trzech grup odłączone od przełącznika starego radaru. TOP 5 tylko wzrosty, poprzednie widoki zachowane.
- Restart 22:01:52 UTC; PANEL I SKANER GOTOWE 22:01:55. Baza /home/ubuntu/ki2/KI.matrix.sqlite3. Tavily + GPT i Telegram włączone. To potwierdzenie startu, NIE pełnego przebiegu ocen AI.
- Kopia SQLite 23.11 poprawna: ki2-20261123T033002831020Z.sqlite3 (8.1G). Kopia 22.11 usunięta na polecenie użytkownika; po usunięciu 14G wolne, 63% zajęcia. To ostatni odczyt, nie stan na jutro.

## Nieweryfikowane / otwarte
1. Potwierdzić wdrożenie fix_ai_data_vps_20261123.py (brak jednoznacznego wyniku instalacji). Zawiera dane przebitego oporu, odległość wybicia i podpięcie odzyskanej historycznej oceny do karty. Nie zakładać wdrożenia na podstawie późniejszych łatek.
2. Sprawdzić końcowy odzysk całej klasy odpowiedzi, zachowanie dat i aktualnej ceny; bez nowych wywołań API, bez nadpisania nowszej oceny i bez wysłania historii jako nowego sygnału.
3. Sprawdzić podczas rynku cały łańcuch TOP5/potencjał/portfel: kwalifikacja → zadanie → odpowiedź → zapis → właściwa karta. Nowa ocena po istotnej zmianie; wspólne członkostwo nie mnoży zadań. Zachować limity.
4. Sprawdzić współpracę wspólnej i starszych kolejek AI: brak równoległych i zbędnych kolejnych płatnych ocen tego samego materiału. Nie deklarować pełnego wspólnego budżetu bez kontroli kodu.
5. Sprawdzić tabele, kolorowe kafelki, portfel, uzasadnienia oraz TOP5 bez kandydatów spadkowych. Nie przywracać interfejsu radaru.
6. Telegram: tylko istotne zdarzenia TOP5, potwierdzonych okazji oraz portfela. Sprawdzić reguły bez testowego wysyłania.
7. Sprawdzić nocną kopię i miejsce przed większymi operacjami.
8. Po poprawkach i celowanych testach: przegląd git diff, dobór plików, commit i push. Nie używać git add . — dużo wcześniejszych zmian, raportów, instalatorów i katalogów paczek. Nie dodawać baz, sekretów ani kopii. Sprawdzić gałąź i remote.

## Zasady użytkownika
Naprawiać problem systemowy, nie pojedyncze tickery. AI automatycznie dla TOP5, dużego potencjału i portfela oraz na żądanie. Trwałe śledzenie po opuszczeniu TOP5. Brak wyższego oporu nie odrzuca spółki: zachować przebity poziom, wielkość wybicia i warunki utrzymania/zanegowania. Konkretne opisy co/czemu/dlaczego z danymi. Zachować wygląd i obecne limity. Bez płatnych testów i wiadomości testowych.

## Lokalizacja i weryfikacja
Projekt lokalny: C:\Users\szela\OneDrive\Desktop\KI\2 KI. VPS: /home/ubuntu/ki2. Ostatni git status potwierdza liczne niezacommitowane pliki; radar_ai.py i test_radar_ai_20261122.py nieśledzone. Nie traktować wszystkich zmian jako wykonanych dzisiaj. Użytkownik wykonywał polecenia VPS; lokalny stan nie jest dowodem identyczności produkcji.
