(() => {
  const titleArtwork = [
  [
    "-20201",
    "Dandadan",
    "tt30217403",
    "MV5BYWFhOWMxNTYtZThiMi00ZmQ5LTlmODktN2QwNzUyZjMyZGQzXkEyXkFqcGc@"
  ],
  [
    "-20202",
    "Blue Box",
    "tt32639706",
    "MV5BMTI1OTE2ZWQtOWI0NC00ZTZhLTgwZTEtNmJhZGVmOWFmOGJlXkEyXkFqcGc@"
  ],
  [
    "-20203",
    "Sakamoto Days",
    "tt17069148",
    "MV5BNTM4MmZiNjEtOGY0MC00MGM0LTkxZjEtODUxMmJmZWEwOWU3XkEyXkFqcGc@"
  ],
  [
    "-20204",
    "Pluto",
    "tt26737616",
    "MV5BZTI1YTYxMzgtMzM5MS00YWQzLTk1YTAtNWE2NTJhODVhNTZlXkEyXkFqcGc@"
  ],
  [
    "-20205",
    "Heavenly Delusion",
    "tt22817632",
    "MV5BMmU1MmQ4NWEtNjhmZC00NDRmLTkwMzctNGE3YTU1YzFmMGI4XkEyXkFqcGc@"
  ],
  [
    "-20206",
    "Cyberpunk: Edgerunners",
    "tt12590266",
    "MV5BNjUwY2RlMjctYTA4My00NzNjLTlmYzQtMTg0NzM0ZDU5ZGY0XkEyXkFqcGc@"
  ],
  [
    "-20207",
    "Spy x Family",
    "tt13706018",
    "MV5BZDkwNjc0NWEtNzJlOC00N2YwLTk4MjktZGFlZDE2Y2QzOWI0XkEyXkFqcGc@"
  ],
  [
    "-20208",
    "Odd Taxi",
    "tt14134550",
    "MV5BMGZiNWNlZDYtNjVhOS00MjMxLWFjZDgtYmE1NjI5YjA4MzdkXkEyXkFqcGc@"
  ],
  [
    "-20209",
    "86",
    "tt13718450",
    "MV5BOWNmY2IzOGItMmQyNy00ZTM0LThiNjItODM3YzdkYjRlNWU1XkEyXkFqcGc@"
  ],
  [
    "-20210",
    "Vivy: Fluorite Eye's Song",
    "tt13851958",
    "MV5BNjA1MzlhOWEtYmQ1OC00MTUwLTliZDQtNGRlYmE4ZTVmMWQxXkEyXkFqcGc@"
  ],
  [
    "-20211",
    "Komi Can't Communicate",
    "tt15100806",
    "MV5BMmY4NzkwNjUtODYxNS00MzQ5LTlhZDItYTAwOTA4MmU5NDBmXkEyXkFqcGc@"
  ],
  [
    "-20212",
    "Great Pretender",
    "tt11680468",
    "MV5BMTQxOWUzODEtMTdlYS00NTc5LWFhM2QtZTM3NjE2ZWZhYWVlXkEyXkFqcGc@"
  ],
  [
    "-20213",
    "Re:Zero",
    "tt5607616",
    "MV5BM2E5YTk1YTQtZWQyMi00MTVhLThmMDktY2QyZmJhZGRkMGUxXkEyXkFqcGc@"
  ],
  [
    "-20214",
    "KonoSuba",
    "tt5370118",
    "MV5BNTQ5NzJjMjgtNDliNC00YTdmLWJiOTQtYWRiMzY4OWU5NGQ3XkEyXkFqcGc@"
  ],
  [
    "-20215",
    "One Punch Man",
    "tt4508902",
    "MV5BNzMwOGQ5MWItNzE3My00ZDYyLTk4NzAtZWIyYWI0NTZhYzY0XkEyXkFqcGc@"
  ],
  [
    "-20216",
    "Yuri on Ice",
    "tt6112556",
    "MV5BMjhkMmY4YjktNTNmYy00NGVjLWI5ZTEtOTQzZDg1NzFlMjM3XkEyXkFqcGc@"
  ],
  [
    "-20217",
    "Devilman Crybaby",
    "tt6660498",
    "MV5BMjRjOGI4M2YtMGQ4NC00OTk3LTg4MWItYjBjYzNiOGI0Y2ZkXkEyXkFqcGc@"
  ],
  [
    "-20001",
    "Anora",
    "tt28607951",
    "MV5BYThiN2M0NTItODRmNC00NDhlLWFiYTgtMWM2YTEyYzI3ZTY1XkEyXkFqcGc@"
  ],
  [
    "-20002",
    "The Substance",
    "tt17526714",
    "MV5BZDQ1NGE5MGMtYzdlZC00ODExLWJlMDMtNWU4NjA5OWYwMDEwXkEyXkFqcGc@"
  ],
  [
    "-20003",
    "Conclave",
    "tt20215234",
    "MV5BYjgxMDI5NmMtNTU3OS00ZDQxLTgxZmEtNzY1ZTBmMDY4NDRkXkEyXkFqcGc@"
  ],
  [
    "-20004",
    "Nickel Boys",
    "tt23055660",
    "MV5BMGRkMzIyY2QtMjc5My00NGRjLWE5ZGUtYjRiMDNjMzAwOTU0XkEyXkFqcGc@"
  ],
  [
    "-20005",
    "The Brutalist",
    "tt8999762",
    "MV5BM2U0MWRjZTMtMDVhNC00MzY4LTgwOTktZGQ2MDdiYTI4OWMxXkEyXkFqcGc@"
  ],
  [
    "-20006",
    "Nosferatu",
    "tt5040012",
    "MV5BY2FhZGE3NmEtNWJjOC00NDI1LWFhMTQtMjcxNmQzZmEwNGIzXkEyXkFqcGc@"
  ],
  [
    "-20007",
    "Wicked",
    "tt1262426",
    "MV5BOWMwYjYzYmMtMWQ2Ni00NWUwLTg2MzAtYzkzMDBiZDIwOTMwXkEyXkFqcGc@"
  ],
  [
    "-20008",
    "A Complete Unknown",
    "tt11563598",
    "MV5BYTA2NTA5NDYtMzlkOC00MTQxLWI0NDQtMzk2M2YzMGE4MTkxXkEyXkFqcGc@"
  ],
  [
    "-20009",
    "Challengers",
    "tt16426418",
    "MV5BZTcyZGIyODctZGJhOS00MWUyLWI5ZWEtMjg4YzhkMDczMDBhXkEyXkFqcGc@"
  ],
  [
    "-20010",
    "Civil War",
    "tt17279496",
    "MV5BYTkzMjc0YzgtY2E0Yi00NDBlLWI0MWUtODY1ZjExMDAyOWZiXkEyXkFqcGc@"
  ],
  [
    "-20011",
    "Godzilla Minus One",
    "tt23289160",
    "MV5BMjc5MjllMGUtMDIwMS00ZDVkLWEzODQtM2NlMTMwMTZhNThmXkEyXkFqcGc@"
  ],
  [
    "-20012",
    "Perfect Days",
    "tt27503384",
    "MV5BNGVmODFkM2MtOTEzMy00MjFjLThjZmYtODMxZmI1MzcyNDkyXkEyXkFqcGc@"
  ],
  [
    "-20013",
    "The Holdovers",
    "tt14849194",
    "MV5BOWY3MjUzZTctOTI5ZC00MDA5LTk4ZTMtZWJjNjRmMzE4ZmI2XkEyXkFqcGc@"
  ],
  [
    "-20014",
    "Past Lives",
    "tt13238346",
    "MV5BYjQyMTNhNjUtN2VmYy00NWRhLTkwOTctMGVmNTBmNDIxYjZhXkEyXkFqcGc@"
  ],
  [
    "-20015",
    "The Zone of Interest",
    "tt7160372",
    "MV5BNjk4MTQ3MGEtZmI4OS00N2NhLWI5ZjgtYWE5ZWVkZGExYTQ1XkEyXkFqcGc@"
  ],
  [
    "-20016",
    "Killers of the Flower Moon",
    "tt5537002",
    "MV5BZWY5ZDVjNTUtODI5Yy00MjFhLWEyM2EtYzZjM2VjZTI0MTBjXkEyXkFqcGc@"
  ],
  [
    "-20017",
    "Anatomy of a Fall",
    "tt17009710",
    "MV5BYTk3MjFkZmQtMThiYi00N2JhLTk2YzItZTE5ZGUxZTIyZDVkXkEyXkFqcGc@"
  ],
  [
    "-20018",
    "The Banshees of Inisherin",
    "tt11813216",
    "MV5BOTkzMWI4OTEtMTk0MS00MTUxLWI4NTYtYmRiNWM4Zjc1MGRhXkEyXkFqcGc@"
  ],
  [
    "-20019",
    "Aftersun",
    "tt19512922",
    "MV5BMTFhYjMzYzYtZWQxNy00YWYyLWE1NDktMjlhYTFiODY2NTkzXkEyXkFqcGc@"
  ],
  [
    "-20020",
    "Decision to Leave",
    "tt12477480",
    "MV5BN2NhZjcxYjItNDhlOC00Y2U2LWE4NDktMDJhNTQ1NzNjMmNmXkEyXkFqcGc@"
  ],
  [
    "-20021",
    "The Worst Person in the World",
    "tt10370710",
    "MV5BZGEyYzBiYmItZDM4OC00NTdmLWJlYzctODdiM2E2MjZmYTU2XkEyXkFqcGc@"
  ],
  [
    "-20022",
    "Drive My Car",
    "tt14039582",
    "MV5BOGE5ZWRhYjYtNzVkMS00ZGU3LTg2MTMtODYyMmJlMDMyZjU0XkEyXkFqcGc@"
  ],
  [
    "-20023",
    "The Power of the Dog",
    "tt10293406",
    "MV5BNzgyMzA2NDEtZWUxNy00MDNmLTllMDYtNzZmNTU5ZWVmMzhlXkEyXkFqcGc@"
  ],
  [
    "-20024",
    "CODA",
    "tt10366460",
    "MV5BNzIzOTNjOTQtM2QzOC00NjFlLTljZDUtZmI4Yjg1YTkyMTBiXkEyXkFqcGc@"
  ],
  [
    "-20025",
    "Minari",
    "tt10633456",
    "MV5BNWVmNDE3YzMtZWQ3Ny00YjhkLWEzN2QtZjNhYWNlMGI2N2NkXkEyXkFqcGc@"
  ],
  [
    "-20026",
    "Promising Young Woman",
    "tt9620292",
    "MV5BZDMyNTQ5ODYtMjU3YS00MjM3LWFmOGMtZjZlNDA3YWE3YjM0XkEyXkFqcGc@"
  ],
  [
    "-20027",
    "Portrait of a Lady on Fire",
    "tt8613070",
    "MV5BZjJlYWJlYmMtNjMyMS00ZDgxLTlmNjAtOTJhMzBiZWM5N2VmXkEyXkFqcGc@"
  ],
  [
    "-20028",
    "Jojo Rabbit",
    "tt2584384",
    "MV5BYmFmNmUyMjYtZTFjNS00OWQyLThhZmMtMGZkYTQ3YjY0ZDQ1XkEyXkFqcGc@"
  ],
  [
    "-20029",
    "The Farewell",
    "tt8637428",
    "MV5BYjdlZDI1OWYtZWU4MC00NDhkLThmOWEtMTZiODFhZThkMjA4XkEyXkFqcGc@"
  ],
  [
    "-20030",
    "Once Upon a Time in Hollywood",
    "tt7131622",
    "MV5BMzMzNmViNjYtN2ViNi00NDM3LWFlMmItNDYyMGIzY2EzZjE2XkEyXkFqcGc@"
  ],
  [
    "-20031",
    "Marriage Story",
    "tt7653254",
    "MV5BNmE0OWJlM2MtNzhmMi00YmQyLTlmY2EtZmUzNzBiNGRlN2JkXkEyXkFqcGc@"
  ],
  [
    "-20032",
    "A Quiet Place",
    "tt6644200",
    "MV5BMjI0MDMzNTQ0M15BMl5BanBnXkFtZTgwMTM5NzM3NDM@"
  ],
  [
    "-20033",
    "Hereditary",
    "tt7784604",
    "MV5BNTEyZGQwODctYWJjZi00NjFmLTg3YmEtMzlhNjljOGZhMWMyXkEyXkFqcGc@"
  ],
  [
    "-20034",
    "Lady Bird",
    "tt4925292",
    "MV5BNjk5MzcyOWQtNzE1Mi00NzdmLTlkM2QtOTdjZThhMDc2Y2NjXkEyXkFqcGc@"
  ],
  [
    "-20035",
    "Amour",
    "tt1602620",
    "MV5BMTk1NTc3NDc4MF5BMl5BanBnXkFtZTcwNjYwNDk0OA@@"
  ],
  [
    "-20036",
    "The Worst Person in the World",
    "tt10370710",
    "MV5BZGEyYzBiYmItZDM4OC00NTdmLWJlYzctODdiM2E2MjZmYTU2XkEyXkFqcGc@"
  ],
  [
    "-20101",
    "Shogun",
    "tt2788316",
    "MV5BZmJkMDRjYzEtMWI3Ny00OWE3LWJlNTItMGQ1MTQzMzc3NDY5XkEyXkFqcGc@"
  ],
  [
    "-20102",
    "Fallout",
    "tt12637874",
    "MV5BYzE1MTZmY2ItMTgxNi00OGU5LTk4NTItMmY2ODFhYzhjZjRkXkEyXkFqcGc@"
  ],
  [
    "-20103",
    "The Penguin",
    "tt15435876",
    "MV5BYmU3MzYzOWEtOTdkZi00YzA1LTliMzQtNDdiZDBjY2FiNmFlXkEyXkFqcGc@"
  ],
  [
    "-20104",
    "Ripley",
    "tt11016042",
    "MV5BMmI0NzgyY2ItODVmMy00YzQzLWI3ODAtMzExZDMxYWU0YmZhXkEyXkFqcGc@"
  ],
  [
    "-20105",
    "Baby Reindeer",
    "tt13649112",
    "MV5BNzlmY2E1OTUtMjEzZi00Y2YxLWI5NmMtZmZhOWZkMjIzMDJiXkEyXkFqcGc@"
  ],
  [
    "-20106",
    "The Gentlemen",
    "tt13210838",
    "MV5BMzM0YzFhMTYtYjZkNS00MWRmLTg2ZDgtY2MzYjQ5ODVmOTI1XkEyXkFqcGc@"
  ],
  [
    "-20107",
    "Palm Royale",
    "tt8888540",
    "MV5BMjRkZjE0M2QtOTE5OC00MTE0LWE1YTItY2EyYjMxN2IyNDQwXkEyXkFqcGc@"
  ],
  [
    "-20108",
    "3 Body Problem",
    "tt13016388",
    "MV5BZTI4ZGFmMmItOTNjZS00ZDBiLWJlZGUtZjI0ZjIxOTM4MjQ1XkEyXkFqcGc@"
  ],
  [
    "-20109",
    "Ahsoka",
    "tt13622776",
    "MV5BYTM3MjVjZjUtYTEyMi00OTA5LWExMzEtYjhhYmEyYzMzNTBiXkEyXkFqcGc@"
  ],
  [
    "-20110",
    "Pachinko",
    "tt8888462",
    "MV5BN2QwMTgyZTAtOTM4MS00OGRhLWIzNjQtZmQ3Yzc5NmNiYzhlXkEyXkFqcGc@"
  ],
  [
    "-20111",
    "Silo",
    "tt14688458",
    "MV5BN2E5ODJmOTUtYTk0NS00NmFiLTk0MTgtZDRlNzE1YmExMjk4XkEyXkFqcGc@"
  ],
  [
    "-20112",
    "Reacher",
    "tt9288030",
    "MV5BMmE0YTA3MTItMjhiNC00MGQ3LTllZDktNGNiZWY1OWFmNmM1XkEyXkFqcGc@"
  ],
  [
    "-20113",
    "The Day of the Jackal",
    "tt24053860",
    "MV5BYmI3NDY1MGYtNTJmNy00NjA3LTk1OWUtM2IyN2M3MjFiMTZkXkEyXkFqcGc@"
  ],
  [
    "-20114",
    "Black Doves",
    "tt27995113",
    "MV5BMDQyNzE2NmYtMzExMy00NTBjLWE4ODItNjI1OTNkZWVjNDUyXkEyXkFqcGc@"
  ],
  [
    "-20115",
    "Slow Horses",
    "tt5875444",
    "MV5BMmM2NDhmYjktNTIzZC00YjIwLWE1ZmUtNzM1MTNiMTU2NjdjXkEyXkFqcGc@"
  ],
  [
    "-20116",
    "The Curse",
    "tt13623608",
    "MV5BYTZjMDgzYzktZDUxNi00ZWVhLWI1Y2UtZTlhZWQ2NDk3ZTg1XkEyXkFqcGc@"
  ],
  [
    "-20117",
    "Poker Face",
    "tt14269590",
    "MV5BZmEwZWEyMTktMmVmMy00YjE4LWEzNWEtMjc2Zjk5NWM3MjkxXkEyXkFqcGc@"
  ],
  [
    "-20119",
    "Beef",
    "tt14403178",
    "MV5BMGNlNDkyYzItNTg5Yy00NGFiLWJhYTctODE5NjNkYjk4ZDUwXkEyXkFqcGc@"
  ],
  [
    "-20120",
    "The White Lotus",
    "tt13406094",
    "MV5BZmM1MGM0MDQtZTAzNy00ZGJkLWI4MDUtNjBmMzdhYjhlM2QwXkEyXkFqcGc@"
  ],
  [
    "-20121",
    "Station Eleven",
    "tt10574236",
    "MV5BNWJhMTg4NTItYzNhYy00ZDViLTk0NTAtOGMyZTE4YWUxZmM3XkEyXkFqcGc@"
  ],
  [
    "-20122",
    "Yellowjackets",
    "tt11041332",
    "MV5BY2U2MmM2YjMtYjMxYS00OTAxLWExNGQtM2U0ZGFjNTM3MGI5XkEyXkFqcGc@"
  ],
  [
    "-20123",
    "Foundation",
    "tt0804484",
    "MV5BMzY5OGJhYzItNGQyOS00NmU3LWFhOWMtNGY1OGVlNTlmYjc0XkEyXkFqcGc@"
  ],
  [
    "-20124",
    "Only Murders in the Building",
    "tt11691774",
    "MV5BM2M4NjAzMDYtMTU5MS00MWRlLWFiNDEtNTY3OGE1NzdlYzBhXkEyXkFqcGc@"
  ],
  [
    "-20125",
    "Hacks",
    "tt11815682",
    "MV5BMjE0MmM5YzktNGY0NS00ZmQ0LWI1YjEtZjY2NDA4ZmZiNGQ2XkEyXkFqcGc@"
  ],
  [
    "-20126",
    "Invincible",
    "tt6741278",
    "MV5BZGM5MmM2ZDAtMzBjNS00NjMxLWE4ZTMtNzFjMWMxYzU2ZThjXkEyXkFqcGc@"
  ],
  [
    "-20127",
    "The Underground Railroad",
    "tt6704972",
    "MV5BMDAwMGJiYWYtYzVkNy00Y2M0LWIwNjQtYmYxMzNlN2Q2ODU0XkEyXkFqcGc@"
  ],
  [
    "-20128",
    "Mare of Easttown",
    "tt10155688",
    "MV5BZTcxYWE0ZTQtYzg1Yi00Y2EwLWE4YTEtYTFjMTZmZmRkZjUyXkEyXkFqcGc@"
  ],
  [
    "-20129",
    "Fleabag",
    "tt5687612",
    "MV5BMjA4MzU5NzQxNV5BMl5BanBnXkFtZTgwOTg3MDA5NzM@"
  ],
  [
    "-20130",
    "Atlanta",
    "tt4288182",
    "MV5BMDAzMDdkZmEtN2QxMi00NGQ2LTg3MTEtYTBlMmNmYmJjOTc1XkEyXkFqcGc@"
  ],
  [
    "-20131",
    "This Is Us",
    "tt5555260",
    "MV5BNzk4YzY2ZjUtNTQ2YS00MWQ5LTgzZjctZTRlMmZlMzNjNDc3XkEyXkFqcGc@"
  ],
  [
    "-20132",
    "Sharp Objects",
    "tt2649356",
    "MV5BYTY4OTQ0N2EtMDExMC00NTYzLTk0NmItYTRjNDYxOWU5ZDY3XkEyXkFqcGc@"
  ],
  [
    "-20133",
    "Killing Eve",
    "tt7016936",
    "MV5BOWY4NDE3MmQtN2I3OC00NDRjLTk3OWYtNTk5MjhlMDQ0MzU3XkEyXkFqcGc@"
  ],
  [
    "-20134",
    "Pose",
    "tt7562112",
    "MV5BNmU5MDAzNmMtOTEyZS00YjRlLThiMjMtM2ViMGEyODM0MjhiXkEyXkFqcGc@"
  ],
  [
    "-20135",
    "Euphoria",
    "tt8772296",
    "MV5BZjVlN2M2N2MtOWViZC00MzIxLTlhZWEtMTIwNDIwMzE3ZWJiXkEyXkFqcGc@"
  ],
  [
    "-20136",
    "Unbelievable",
    "tt7909970",
    "MV5BNTNhOTViZWYtY2UyMS00ZjkwLTljMzUtYzkwMTM5MDFkYjQ5XkEyXkFqcGc@"
  ],
  [
    "-20137",
    "Mindhunter",
    "tt5290382",
    "MV5BYTk4NDA4MGMtNjliOC00MjExLWI1YzctOTc4NWIxM2I1YjM5XkEyXkFqcGc@"
  ],
  [
    "-20138",
    "Ozark",
    "tt5071412",
    "MV5BZDk1ZTdjOWItNTJmYS00MGIzLThmY2ItZWNiOGY5MzJlNTA5XkEyXkFqcGc@"
  ],
  [
    "-20139",
    "The Marvelous Mrs. Maisel",
    "tt5788792",
    "MV5BZjM3MmFjMzYtMGNiYi00MDZmLTlkM2MtNzI3MDg1MzUwYWY2XkEyXkFqcGc@"
  ]
];
  const additionalArtwork = {};
  for (const [titleId, title, imdbId, imagePath] of titleArtwork) {
    const poster = {
      url: `https://m.media-amazon.com/images/M/${imagePath}._V1_UX500_.jpg`,
      source: `https://www.imdb.com/title/${imdbId}/`
    };
    additionalArtwork[titleId] = poster;
    additionalArtwork[title] = poster;
  }
  const juryDutyPoster = {
    url: "https://static.tvmaze.com/uploads/images/medium_portrait/619/1547538.jpg",
    source: "https://www.tvmaze.com/shows/67367/jury-duty"
  };
  additionalArtwork["-20118"] = juryDutyPoster;
  additionalArtwork["Jury Duty"] = juryDutyPoster;
  window.screenShelfArtwork = Object.freeze({ ...window.screenShelfArtwork, ...additionalArtwork });
})();
