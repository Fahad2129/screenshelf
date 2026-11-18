"""Integration test against a disposable database. Creates no persistent test users."""
import os
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import app
from db import connect

class Journeys(unittest.TestCase):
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
        client=app.test_client()
        def send(path,method="GET",body=None):
            token=client.get("/api/session").get_json()["csrf"]
            return client.open("/api/"+path,method=method,json=body,headers={"X-CSRF-Token":token})
        self.assertEqual(client.get("/").status_code,200)
        self.assertEqual(send("watchlist/-2","PUT",{}).status_code,401)
        self.assertEqual(client.post("/api/register",json={}).status_code,403)
        self.assertEqual(send("register","POST",{"username":"Integration","email":self.email,"password":"TestPass123!"}).status_code,201)
        self.assertEqual(send("admin/titles").status_code,403)
        self.assertEqual(send("watchlist/-2","PUT",{"status":"Watching","last_episode_id":-1}).status_code,200)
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
        with connect() as connection:
            rating=connection.execute("SELECT avg_rating FROM title WHERE title_id=-2").fetchone()["avg_rating"]
            expected=connection.execute("SELECT avg(rating) value FROM review WHERE title_id=-2").fetchone()["value"]
            self.assertEqual(round(rating,2),round(expected,2))
            user=connection.execute("SELECT * FROM users WHERE email=%s",(self.email,)).fetchone()
            self.assertTrue(user["password_hash"].startswith("scrypt:"))
        other=app.test_client()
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
        for resource in ["titles","episodes","genres","people","credits","box-office","users","reviews"]:
            response=send("admin/"+resource)
            self.assertEqual(response.status_code,200,response.get_json())
        title=send("admin/titles","POST",{"name":"Test film","format":"Movie","is_anime":False,"release_year":2026,"status":"Released"}).get_json()["title_id"]
        genre=send("admin/genres","POST",{"genre_name":"Test Genre"}).get_json()["genre_id"]
        person=send("admin/people","POST",{"name":"Test Person"}).get_json()["person_id"]
        self.assertEqual(send("admin/title-genres/"+str(title),"PUT",{"genre_ids":[genre]}).status_code,200)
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
        self.assertEqual(send("titles/9999999").status_code,404)
        print("Verified account, ownership, progress, review CRUD, trigger average, and admin CRUD.")

if __name__=="__main__":
    unittest.main()
