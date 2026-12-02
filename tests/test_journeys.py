"""Integration test against a disposable database. Creates no persistent test users."""
import os
import secrets
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import app
from db import connect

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
        app.config["TESTING"]=True

    @classmethod
    def tearDownClass(cls):
        with connect() as connection:
            connection.execute("DELETE FROM users WHERE email IN (%s,%s)",(cls.email,cls.other))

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
        self.assertEqual(client.post("/api/register",json={}).status_code,403)
        self.assertEqual(send("register","POST",{"username":"Integration","email":self.email,"password":"TestPass123!"}).status_code,201)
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
        picks=send("recommendations?category=series").get_json()["items"]
        self.assertTrue(picks)
        self.assertNotIn(-2,[item["title_id"] for item in picks])
        self.assertTrue(any(item["liked_genres"] for item in picks))
        pick_id=picks[0]["title_id"]
        self.assertEqual(send(f"recommendations/{pick_id}/dismiss","PUT").status_code,200)
        self.assertNotIn(pick_id,[row["title_id"] for row in send("recommendations?category=series").get_json()["items"]])
        self.assertEqual(send(f"recommendations/{pick_id}/dismiss","DELETE").status_code,200)
        similar=send("recommendations?category=series&similar=-2&priority=genres").get_json()["items"]
        self.assertTrue(similar and all(row["shared_genres"] for row in similar))
        rated=send("catalog?category=series&sort=external").get_json()["items"]
        self.assertTrue(rated[0]["external_score"])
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

if __name__=="__main__":
    unittest.main()
