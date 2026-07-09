# Production

## Australian Competitors

1. [Halaxy](https://support.splose.com/en/articles/4735290-import-data-from-halaxy): AU-focused, popular with psychology and Medicare/DVA billing heavy practices. splose migration guide.
2. [Zanda (formerly Power Diary)](https://support.splose.com/en/articles/4735199-import-data-from-zanda): AU/NZ
3. Cliniko - mentioned on their Compare page, but I have not found a direct migration guide URL yet. Actually a New Zealand-based platform with a very strong Australian user base, known for being clean and easy for large teams to adopt. This is important: Cliniko is technically a NZ company competing in AU, not the other way around.
4. Coreplus - also on their Compare page, no direct guide URL confirmed yet, AU/NZ, NDIS-focused
5. [Gensolve (New Zealand / AU, physio-heavy)](https://support.splose.com/en/articles/9780362-import-data-from-gensolve)
6. [Timely](https://support.splose.com/en/articles/4740654-import-your-data-from-timely): AU/NZ.

## UK-Relevant Competitors

- [WriteUpp](https://support.splose.com/en/articles/11645343-import-your-data-from-writeupp) - the main UK allied health PMS splose is displacing there. splose migration guide:, British PMS, widely used in UK allied health
- [Fresha](https://support.splose.com/en/articles/5000415-import-data-from-fresha)

## Common Migration Source

- [Excel / spreadsheets](https://support.splose.com/en/articles/4740686-import-your-data-from-excel-spreadsheets) - not a competitor, but the most common migration source


## Worth knowing: 

- splose treats WriteUpp as their main UK market competitor, since WriteUpp is purpose-built for UK allied health. Their 300% UK growth claim lines up with actively converting WriteUpp customers, which is probably where a lot of the real import work this role handles actually comes from. The export format from WriteUpp is meaningfully different from Halaxy or Zanda, files come out as ZIP archives with nested folders, not a single flat CSV, so real migrations from WriteUpp require more structural unpacking before any cleaning logic even starts. That's a good thing to know before the technical round.



- A good interview-level observation: splose's strongest differentiation versus all of these competitors is NDIS billing, it's purpose-built for the complex NDIS funding workflow in a way the others aren't. That means the practices most likely to migrate to splose are NDIS-heavy ones, OTs, speech pathologists, support coordinators, which means the data coming in will often include NDIS numbers, plan dates, and fund management fields, exactly the fields in your step 8 schema that we left as empty placeholders because we didn't mock that data. Worth knowing for the technical round.