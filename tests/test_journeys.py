"""Integration test against a disposable database. Creates no persistent test users."""
import os
import json
import secrets
import sys
import unittest
from pathlib import Path
local_hosts={"127.0.0.1","localhost","::1"}
if (os.getenv("DATABASE_URL") or os.getenv("ALLOW_LOCAL_DB_TESTS") != "1"
        or (os.getenv("PGHOST") or "127.0.0.1") not in local_hosts
        or (os.getenv("PGHOSTADDR") and os.getenv("PGHOSTADDR") not in local_hosts)):
    raise RuntimeError("Integration tests require ALLOW_LOCAL_DB_TESTS=1, no DATABASE_URL, and a loopback PGHOST.")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import app
from db import connect
from recommendation_model import POPULAR_RANKING_VERSION, SIGNALS_SQL

class GenreOptions(unittest.TestCase):
    def test_genre_options_are_scoped_to_media_type(self):
        client=app.test_client()
        def names(category):
            response=client.get("/api/genres?category="+category)
            self.assertEqual(response.status_code,200)
            return {row["genre_name"] for row in response.get_json()}

        movies=names("movies")
        series=names("series")
        anime=names("anime")
        self.assertIn("Action",movies & series & anime)
        self.assertFalse({"Adult","Ecchi","Hentai"} & (movies | series | anime))
        self.assertTrue({"Sci-Fi","Science-Fiction","Sports"}.isdisjoint(movies | series | anime))
        source=client.get("/api/genres?category=movies").get_json()
        genre_id=next(row["genre_id"] for row in source if row["genre_name"]=="Science Fiction")
        names_by_id=client.get(f"/api/catalog?category=movies&genre={genre_id}").get_json()["total"]
        names_by_alias=client.get("/api/catalog?category=movies&genre=Sci-Fi").get_json()["total"]
        self.assertGreater(names_by_id,0)
        self.assertEqual(names_by_id,names_by_alias)
        self.assertEqual(client.get("/api/genres?category=unknown").status_code,400)
        self.assertEqual(client.get("/api/catalog?category=movies&genre=Ecchi").status_code,400)
        self.assertEqual(client.get("/api/catalog?category=anime&genre=Ecchi").status_code,400)
        self.assertEqual(client.get("/api/box-office?genre=Ecchi").status_code,400)

class Journeys(unittest.TestCase):
    def delete_issue(self, issue_id):
        with connect() as connection:
            connection.execute("DELETE FROM catalog_issue WHERE issue_id=%s",(issue_id,))

    def account_client(self):
        client=app.test_client()
        client.environ_base["REMOTE_ADDR"]="2001:db8::"+secrets.token_hex(2)
        return client

    def auth_request(self,client,path,form):
        csrf=client.get("/api/session").get_json()["csrf"]
        return client.post("/api/"+path,json=form,headers={"X-CSRF-Token":csrf})

    @classmethod
    def setUpClass(cls):
        cls.email="integration@screenshelf.test"
        cls.other="other@screenshelf.test"
        with connect() as connection:
            connection.execute("DELETE FROM users WHERE email IN (%s,%s)",(cls.email,cls.other))
            connection.execute("DELETE FROM title_neighbors WHERE model_version LIKE 'journey-fixture-%'")
            connection.execute("""
                INSERT INTO title_neighbors(model_version,title_id,neighbor_id,rank,score)
                SELECT 'journey-fixture-v1',-2,t.title_id,
                       row_number() OVER (ORDER BY t.avg_rating DESC NULLS LAST,t.title_id)::smallint,
                       (1.0-row_number() OVER (ORDER BY t.avg_rating DESC NULLS LAST,t.title_id)/100.0)::real
                FROM title t
                WHERE t.title_id<>-2 AND t.status<>'Upcoming'
                  AND NOT EXISTS (
                      SELECT FROM title_genre tg JOIN genre g USING (genre_id)
                      WHERE tg.title_id=t.title_id
                        AND lower(btrim(g.genre_name)) IN ('adult','hentai','ecchi')
                  )
                ORDER BY t.avg_rating DESC NULLS LAST,t.title_id LIMIT 40
            """)
            connection.execute("""
                INSERT INTO recommender_model_state(singleton,model_version,trained_at,params,title_count)
                VALUES (true,'journey-fixture-v1',now(),'{}'::jsonb,40)
                ON CONFLICT (singleton) DO UPDATE SET
                    model_version=excluded.model_version,trained_at=excluded.trained_at,
                    params=excluded.params,title_count=excluded.title_count
            """)
        app.config["TESTING"]=True

    @classmethod
    def tearDownClass(cls):
        with connect() as connection:
            connection.execute("DELETE FROM users WHERE email IN (%s,%s)",(cls.email,cls.other))
            connection.execute("DELETE FROM title_neighbors WHERE model_version LIKE 'journey-fixture-%'")

    def test_complete_journey(self):
        client=self.account_client()
        def send(path,method="GET",body=None):
            token=client.get("/api/session").get_json()["csrf"]
            return client.open("/api/"+path,method=method,json=body,headers={"X-CSRF-Token":token})
        self.assertEqual(client.get("/").status_code,200)
        home=client.get("/api/home")
        self.assertEqual(home.status_code,200)
        self.assertNotIn("Set-Cookie",home.headers)
        self.assertNotIn("Cookie",home.headers.get("Vary",""))
        payload=home.get_json()
        self.assertEqual([title["name"] for title in payload["featured"]],
                         ["Inception","The Last of Us","Attack on Titan"])
        self.assertTrue(all(title.get("artwork",{}).get("url") for title in payload["featured"]))
        self.assertEqual(send("watchlist/-2","PUT",{}).status_code,401)
        self.assertEqual(send("recommendations").status_code,401)
        self.assertEqual(client.post("/api/register",json={}).status_code,403)
        self.assertEqual(send("register","POST",{"username":"Integration","email":self.email,"password":"TestPass123!"}).status_code,201)
        with connect() as connection:
            user=connection.execute("SELECT * FROM users WHERE email=%s",(self.email,)).fetchone()
        self.assertEqual(send("admin/titles").status_code,403)
        self.assertEqual(send("admin/audit").status_code,403)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Watching","last_episode_id":-1}).status_code,200)
        resume=send("continue-watching").get_json()
        self.assertEqual([(row["title_id"],row["episode_no"]) for row in resume],[(-2,2)])
        self.assertEqual(resume[0]["episodes_watched"],1)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Completed"}).status_code,200)
        self.assertEqual(send("titles/-2").get_json()["title"]["last_episode_id"],-1)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Watching"}).status_code,200)
        advance={"status":"Watching","last_episode_id":resume[0]["next_episode_id"],"previous_episode_id":-1}
        self.assertEqual(send("watchlist/-2/next","POST",{"previous_episode_id":-1}).status_code,200)
        self.assertEqual(send("watchlist/-2","PUT",advance).status_code,409)
        self.assertEqual(send("continue-watching").get_json()[0]["episodes_watched"],2)
        self.assertEqual(send("titles/-2/issues","POST",{"kind":"Poster","description":"Test image report"}).status_code,201)
        self.assertEqual(send("admin/catalog-quality").status_code,403)
        self.assertEqual(send("catalog?watchlist=1&sort=updated").get_json()["items"][0]["title_id"],-2)
        dashboard = send("catalog?watchlist=1&status=Watching").get_json()
        self.assertEqual(dashboard["dashboard"], [{"status": "Watching", "total": 1}])
        self.assertEqual([item["title_id"] for item in dashboard["items"]], [-2])
        self.assertEqual(send("catalog?watchlist=1&status=Dropped").get_json()["total"], 0)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Watching","last_episode_id":-3}).status_code,409)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Completed","last_episode_id":-2}).status_code,200)
        self.assertEqual(send("reviews/-2","POST",{"rating":9,"comment":"Good"}).status_code,200)
        self.assertEqual(send("reviews/-2","POST",{"rating":8}).status_code,409)
        self.assertEqual(send("reviews/-2","PATCH",{"rating":11}).status_code,400)
        self.assertEqual(send("reviews/-2","PATCH",{"rating":7,"comment":"Updated"}).status_code,200)
        self.assertEqual(send("reviews").get_json()[0]["rating"],7)
        detail=send("titles/-2").get_json()
        self.assertIn({"rating":7,"total":1},detail["ratings"])
        self.assertEqual(float(detail["title"]["avg_rating"]),7)
        self.assertIn("TVmaze",[row["provider"] for row in detail["external_ratings"]])
        recommendations=send("recommendations").get_json()
        picks=recommendations["items"]
        self.assertTrue(recommendations["personalized"])
        self.assertEqual(recommendations["model"],"embedding-neighbors")
        self.assertTrue(picks)
        self.assertNotIn(-2,[item["title_id"] for item in picks])
        because=next(row for row in recommendations["rows"] if row["kind"]=="because")
        self.assertEqual(because["seed"]["id"],-2)
        self.assertEqual(because["reason"],"watched")
        with connect() as connection:
            cached=connection.execute(
                "SELECT based_on_event_id,model_version,computed_at FROM user_recommendations WHERE user_id=%s",
                (user["user_id"],),
            ).fetchone()
            impression_count=connection.execute(
                "SELECT count(*) AS count FROM interaction_event WHERE user_id=%s AND event_type='impression'",
                (user["user_id"],),
            ).fetchone()["count"]
        repeated=send("recommendations").get_json()
        self.assertEqual(repeated["model_version"],recommendations["model_version"])
        with connect() as connection:
            cached_again=connection.execute(
                "SELECT based_on_event_id,model_version,computed_at FROM user_recommendations WHERE user_id=%s",
                (user["user_id"],),
            ).fetchone()
            impression_count_again=connection.execute(
                "SELECT count(*) AS count FROM interaction_event WHERE user_id=%s AND event_type='impression'",
                (user["user_id"],),
            ).fetchone()["count"]
        self.assertEqual(cached_again,cached)
        self.assertTrue(cached_again["model_version"].endswith(":" + POPULAR_RANKING_VERSION))
        self.assertGreater(impression_count_again,impression_count)
        pick_id=picks[0]["title_id"]
        self.assertEqual(send(f"recommendations/{pick_id}/dismiss","PUT").status_code,200)
        self.assertNotIn(pick_id,[
            row["title_id"] for row in send("recommendations").get_json()["items"]
        ])
        self.assertEqual(send(f"recommendations/{pick_id}/dismiss","DELETE").status_code,200)
        similar=send("recommendations?similar=-2").get_json()
        self.assertEqual([row["kind"] for row in similar["rows"]],["similar"])
        self.assertNotIn(-2,[row["title_id"] for row in similar["items"]])
        rated=send("catalog?category=series&sort=external").get_json()["items"]
        self.assertTrue(rated[0]["external_score"])
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Watching","last_episode_id":-2}).status_code,200)
        send("recommendations")
        with connect() as connection:
            after_status=connection.execute(
                "SELECT based_on_event_id FROM user_recommendations WHERE user_id=%s",
                (user["user_id"],),
            ).fetchone()["based_on_event_id"]
            connection.execute("""
                INSERT INTO title_neighbors(model_version,title_id,neighbor_id,rank,score)
                SELECT 'journey-fixture-v2',title_id,neighbor_id,rank,score
                FROM title_neighbors WHERE model_version='journey-fixture-v1'
            """)
            connection.execute("""
                UPDATE recommender_model_state SET model_version='journey-fixture-v2',trained_at=now()
                WHERE singleton=true
            """)
        self.assertGreater(after_status,cached["based_on_event_id"])
        send("recommendations")
        with connect() as connection:
            self.assertEqual(connection.execute(
                "SELECT model_version FROM user_recommendations WHERE user_id=%s",
                (user["user_id"],),
            ).fetchone()["model_version"],"journey-fixture-v2")
        with connect() as connection:
            rating=connection.execute("SELECT avg_rating FROM title WHERE title_id=-2").fetchone()["avg_rating"]
            expected=connection.execute("SELECT avg(rating) value FROM review WHERE title_id=-2").fetchone()["value"]
            self.assertEqual(round(rating,2),round(expected,2))
            user=connection.execute("SELECT * FROM users WHERE email=%s",(self.email,)).fetchone()
            self.assertTrue(user["password_hash"].startswith("scrypt:"))
        other=self.account_client()
        token=other.get("/api/session").get_json()["csrf"]
        self.assertEqual(other.post("/api/register",json={"username":"OtherTest","email":self.other,"password":"TestPass123!"},headers={"X-CSRF-Token":token}).status_code,201)
        token=other.get("/api/session").get_json()["csrf"]
        other.delete("/api/reviews/-2",headers={"X-CSRF-Token":token})
        self.assertEqual(len(send("reviews").get_json()),1)
        self.assertEqual(send("profile","PATCH",{"username":"Integration updated","country":"Pakistan"}).status_code,200)
        self.assertEqual(send("logout","POST").status_code,200)
        self.assertEqual(send("login","POST",{"email":self.email,"password":"wrongpass"}).status_code,401)
        self.assertEqual(send("login","POST",{"email":self.email,"password":"TestPass123!"}).status_code,200)
        self.assertEqual(send("reviews/-2","DELETE").status_code,200)
        self.assertEqual(send("watchlist/-2","DELETE").status_code,200)
        with connect() as connection:
            connection.execute("UPDATE users SET role='Admin' WHERE email=%s",(self.email,))
        reports=send("admin/catalog-quality?check=reports").get_json()
        issue=next(row for row in reports if row["description"]=="Test image report")
        self.addCleanup(self.delete_issue,issue["issue_id"])
        self.assertEqual(send(f"admin/catalog-quality/{issue['issue_id']}","PATCH").status_code,200)
        def clear_audit():
            with connect() as connection:
                connection.execute("DELETE FROM admin_audit WHERE actor_id=%s",(user["user_id"],))
        self.addCleanup(clear_audit)
        for resource in ["titles","episodes","genres","people","credits","box-office","users","reviews"]:
            response=send("admin/"+resource)
            self.assertEqual(response.status_code,200,response.get_json())
        title=send("admin/titles","POST",{"name":"Test film","format":"Movie","is_anime":False,"release_year":2026,"status":"Released"}).get_json()["title_id"]
        genre=send("admin/genres","POST",{"genre_name":"Test Genre"}).get_json()["genre_id"]
        person=send("admin/people","POST",{"name":"Test Person"}).get_json()["person_id"]
        self.assertEqual(send("admin/title-genres/"+str(title),"PUT",{"genre_ids":[genre]}).status_code,200)
        self.assertIn(genre,[row["genre_id"] for row in send("genres?category=movies").get_json()])
        self.assertNotIn(genre,[row["genre_id"] for row in send("genres?category=series").get_json()])
        credit=send("admin/credits","POST",{"title_id":title,"person_id":person,"role_type":"Director"}).get_json()["credit_id"]
        box=send("admin/box-office","POST",{"title_id":title,"region":"Test","gross_amount":100,"currency":"USD","source":"https://example.com/source"}).get_json()["box_office_id"]
        self.assertEqual(send("admin/box-office/"+str(box),"PATCH",{"gross_amount":200}).status_code,200)
        self.assertEqual(send("admin/episodes","POST",{"title_id":title,"name":"Invalid","season_no":1,"episode_no":1}).status_code,409)
        self.assertEqual(send("admin/titles/"+str(title),"PATCH",{"name":"Changed"}).status_code,200)
        series=send("admin/titles","POST",{"name":"Test series","format":"Series","status":"Released"}).get_json()["title_id"]
        episode=send("admin/episodes","POST",{"title_id":series,"name":"Pilot","season_no":1,"episode_no":1}).get_json()["episode_id"]
        self.assertEqual(send("admin/episodes/"+str(episode),"PATCH",{"name":"First"}).status_code,200)
        for resource,identifier in [("episodes",episode),("titles",series),("credits",credit),("box-office",box),("titles",title),("genres",genre),("people",person)]:
            self.assertEqual(send("admin/"+resource+"/"+str(identifier),"DELETE").status_code,200)
        audit=[entry for entry in send("admin/audit").get_json()
               if entry["actor_id"]==user["user_id"] and entry["resource"]=="title"
               and entry["record_key"]=={"title_id":title}]
        self.assertEqual([entry["action"] for entry in audit],["DELETE","UPDATE","INSERT"])
        self.assertEqual(audit[1]["changed_fields"],["name"])
        self.assertEqual(send("titles/9999999").status_code,404)
        print("Verified account, ownership, progress, review CRUD, trigger average, and admin CRUD.")

    def test_explorer_and_advanced_filters(self):
        client=app.test_client()
        landing=client.get("/").get_data(as_text=True)
        self.assertIn('data-view="home"',landing)
        self.assertIn('data-view="catalog"',landing)
        self.assertIn('id="library"',landing)
        self.assertIn('id="library" tabindex="-1" aria-labelledby="library-heading" hidden',landing)
        filtered=client.get("/api/catalog?year_from=2010&year_to=2010&runtime_min=120&box_office=1").get_json()
        self.assertTrue(filtered["items"])
        self.assertTrue(all(title["release_year"]==2010 and title["runtime_min"]>=120 for title in filtered["items"]))
        self.assertEqual(client.get("/api/catalog?q=Inception").get_json()["items"][0]["title_id"],-4)
        self.assertEqual(client.get("/api/catalog?runtime_min=150&runtime_max=120").status_code,400)
        rankings=client.get("/api/box-office?scope=release&year=2016").get_json()
        self.assertTrue(rankings)
        self.assertEqual(rankings[0]["rank"],1)
        self.assertTrue(all(row["currency"]=="USD" and row["region"]=="Worldwide" and
                            "/releasegroup/" in row["source"] and row["release_year"]==2016 for row in rankings))

    def test_login_throttling(self):
        client=self.account_client()
        form={"email":"absent@screenshelf.test","password":"Wrong-password"}
        for _ in range(8):
            self.assertEqual(self.auth_request(client,"login",form).status_code,401)
        self.assertEqual(self.auth_request(client,"login",form).status_code,429)

    def test_interaction_signals_and_impressions(self):
        email="events-{}@screenshelf.test".format(secrets.token_hex(4))
        client=self.account_client()
        guest_open_count=None
        with connect() as connection:
            guest_open_count=connection.execute(
                "SELECT count(*) AS count FROM interaction_event WHERE title_id=-1 AND event_type='title_open'"
            ).fetchone()["count"]
        self.assertEqual(client.get("/api/titles/-1").status_code,200)
        with connect() as connection:
            self.assertEqual(connection.execute(
                "SELECT count(*) AS count FROM interaction_event WHERE title_id=-1 AND event_type='title_open'"
            ).fetchone()["count"],guest_open_count)
        csrf=client.get("/api/session").get_json()["csrf"]
        self.assertEqual(client.post("/api/register",json={
            "username":"EventTest"+secrets.token_hex(3),"email":email,"password":"TestPass123!"
        },headers={"X-CSRF-Token":csrf}).status_code,201)
        with connect() as connection:
            user_id=connection.execute("SELECT user_id FROM users WHERE email=%s",(email,)).fetchone()["user_id"]
        self.addCleanup(lambda: self._delete_user(email))
        def send(path,method="GET",body=None):
            token=client.get("/api/session").get_json()["csrf"]
            return client.open("/api/"+path,method=method,json=body,headers={"X-CSRF-Token":token})
        fallback=send("recommendations").get_json()
        self.assertFalse(fallback["personalized"])
        self.assertEqual(fallback["model"],"catalog-popularity")
        for _ in range(2):
            self.assertEqual(client.get("/api/titles/-1").status_code,200)
        with connect() as connection:
            self.assertEqual(connection.execute(
                """SELECT count(*) AS count FROM interaction_event
                   WHERE user_id=%s AND title_id=-1 AND event_type='title_open'""",
                (user_id,),
            ).fetchone()["count"],1)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Plan to Watch"}).status_code,200)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Completed","last_episode_id":-2}).status_code,200)
        with connect() as connection:
            event_types=connection.execute(
                """SELECT event_type FROM interaction_event WHERE user_id=%s AND title_id=-2
                   ORDER BY id""",(user_id,),
            ).fetchall()
            self.assertEqual([row["event_type"] for row in event_types],["watchlist_change","watchlist_change"])
            signals=connection.execute(SIGNALS_SQL,(user_id,)*7).fetchall()
            self.assertTrue(any(row["title_id"]==-2 and row["strength"]>0 for row in signals))
        self.assertEqual(send("watchlist/-2","DELETE").status_code,200)
        with connect() as connection:
            signals=connection.execute(SIGNALS_SQL,(user_id,)*7).fetchall()
            self.assertFalse(any(row["title_id"]==-2 for row in signals))
            self.assertEqual(connection.execute(
                """SELECT count(*) AS count FROM interaction_event
                   WHERE user_id=%s AND title_id=-2 AND event_type='watchlist_change'""",(user_id,),
            ).fetchone()["count"],3)
        self.assertEqual(send("reviews/-2","POST",{"rating":9}).status_code,200)
        with connect() as connection:
            signals=connection.execute(SIGNALS_SQL,(user_id,)*7).fetchall()
            self.assertTrue(any(row["title_id"]==-2 and row["strength"]>0 for row in signals))
        self.assertEqual(send("reviews/-2","DELETE").status_code,200)
        with connect() as connection:
            signals=connection.execute(SIGNALS_SQL,(user_id,)*7).fetchall()
            self.assertFalse(any(row["title_id"]==-2 for row in signals))
            based_on=connection.execute(
                """SELECT COALESCE(max(id),0) AS id FROM interaction_event
                   WHERE user_id=%s AND event_type<>'impression'""",(user_id,),
            ).fetchone()["id"]
            connection.execute("""
                INSERT INTO user_recommendations(user_id,payload,based_on_event_id,model_version,computed_at)
                VALUES (%s,'{"rows":[]}',%s,
                    (SELECT model_version FROM recommender_model_state WHERE singleton=true),now())
                ON CONFLICT (user_id) DO UPDATE SET payload=excluded.payload,
                  based_on_event_id=excluded.based_on_event_id,model_version=excluded.model_version,
                  computed_at=excluded.computed_at
            """,(user_id,based_on))
        response=send("recommendations").get_json()
        self.assertTrue(response["items"])
        with connect() as connection:
            self.assertEqual(connection.execute(
                "SELECT based_on_event_id FROM user_recommendations WHERE user_id=%s",(user_id,),
            ).fetchone()["based_on_event_id"],based_on)
            self.assertGreater(connection.execute(
                """SELECT count(*) AS count FROM interaction_event
                   WHERE user_id=%s AND event_type='impression'""",(user_id,),
            ).fetchone()["count"],0)
            self.assertEqual(connection.execute(
                """SELECT count(*) AS count FROM interaction_event
                   WHERE user_id=%s AND title_id=-2 AND event_type='review_change'""",(user_id,),
            ).fetchone()["count"],2)
            state=connection.execute(
                """SELECT model_version,trained_at,params,title_count
                   FROM recommender_model_state WHERE singleton=true"""
            ).fetchone()
        with connect() as connection:
            connection.execute("DELETE FROM recommender_model_state WHERE singleton=true")
        try:
            untrained=send("recommendations")
            self.assertEqual(untrained.status_code,200)
            self.assertFalse(untrained.get_json()["personalized"])
            self.assertEqual(untrained.get_json()["model"],"catalog-popularity")
        finally:
            with connect() as connection:
                connection.execute("""
                    INSERT INTO recommender_model_state(singleton,model_version,trained_at,params,title_count)
                    VALUES (true,%s,%s,%s::jsonb,%s)
                """,(state["model_version"],state["trained_at"],json.dumps(state["params"]),state["title_count"]))

    def test_empty_event_table_backfills_and_upgrade_is_repeatable(self):
        migration=Path(__file__).resolve().parents[1]/"database"/"application.sql"
        with connect() as connection:
            connection.execute("TRUNCATE interaction_event RESTART IDENTITY")
        with connect() as connection:
            connection.execute(migration.read_text(encoding="utf-8-sig"))
        with connect() as connection:
            expected=connection.execute("""
                SELECT (SELECT count(*) FROM watchlist_entry)+(SELECT count(*) FROM review) AS count
            """).fetchone()["count"]
            actual=connection.execute("SELECT count(*) AS count FROM interaction_event").fetchone()["count"]
            self.assertEqual(actual,expected)
        with connect() as connection:
            connection.execute(migration.read_text(encoding="utf-8-sig"))
        with connect() as connection:
            self.assertEqual(connection.execute(
                "SELECT count(*) AS count FROM interaction_event"
            ).fetchone()["count"],expected)

    def test_replace_model_rows_copies_and_swaps_atomically(self):
        try:
            import recommender_training
        except ImportError as error:
            self.skipTest("Training dependencies are not installed: {}".format(error))
        from datetime import datetime, timezone

        model_version="integration-copy-{}".format(secrets.token_hex(8))
        rollback=RuntimeError("rollback integration test changes")
        with connect() as connection:
            previous_state=connection.execute(
                "SELECT model_version FROM recommender_model_state WHERE singleton=true"
            ).fetchone()
            previous_versions=connection.execute(
                "SELECT DISTINCT model_version FROM title_neighbors ORDER BY model_version"
            ).fetchall()
            title_ids=connection.execute(
                "SELECT title_id FROM title ORDER BY title_id LIMIT 2"
            ).fetchall()
            self.assertEqual(len(title_ids),2)
            try:
                with connection.transaction():
                    recommender_training.replace_model_rows(
                        connection,
                        [{"title_id":title_ids[0]["title_id"],
                          "neighbor_id":title_ids[1]["title_id"],
                          "rank":1,"score":0.9}],
                        model_version,{"k":1},2,datetime.now(timezone.utc),
                    )
                    self.assertEqual(
                        connection.execute(
                            "SELECT DISTINCT model_version FROM title_neighbors"
                        ).fetchall(),
                        [{"model_version":model_version}],
                    )
                    self.assertEqual(
                        connection.execute(
                            "SELECT model_version FROM recommender_model_state WHERE singleton=true"
                        ).fetchone()["model_version"],
                        model_version,
                    )
                    raise rollback
            except RuntimeError as error:
                if error is not rollback:
                    raise
            self.assertEqual(
                connection.execute(
                    "SELECT model_version FROM recommender_model_state WHERE singleton=true"
                ).fetchone(),
                previous_state,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT DISTINCT model_version FROM title_neighbors ORDER BY model_version"
                ).fetchall(),
                previous_versions,
            )

    @staticmethod
    def _delete_user(email):
        with connect() as connection:
            connection.execute("DELETE FROM users WHERE email=%s",(email,))

if __name__=="__main__":
    unittest.main()
