import unittest
from web.server import movies, status, recommend, chat, ChatRequest, Message, detail
from unittest.mock import patch
class WebTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(status()["movies"],1682)
        result=movies(q="Toy Story",genre="",sort="popular",page=1,limit=24,min_rating=0,min_year=1922,max_year=1998)
        self.assertTrue(any("Toy Story" in m["title"] for m in result["items"]))
    def test_local_chat(self):
        with patch("web.server.settings",return_value={"poster":"","ai":"","model":"","base":""}):
            result=chat(ChatRequest(messages=[Message(role="user",content="فیلم کمدی")]))
            self.assertEqual(result["mode"],"local")
            self.assertTrue(result["items"])
            self.assertTrue(all("Comedy" in m["genres"] for m in result["items"]))
    def test_movie_details(self):
        with patch("web.server.settings",return_value={"poster":"","ai":"","model":"","base":""}):
            self.assertEqual(detail(1)["image_status"],"unconfigured")
    def test_recommend(self):
        result=recommend(1,12)
        self.assertEqual(len(result["items"]),12)
    def test_poster_integration_mock(self):
        with patch("web.server.settings",return_value={"poster":"test","ai":"","model":"","base":""}),patch("web.server.poster_details",return_value={"poster":"https://example.com/poster.jpg","plot":"Test","imdb_rating":8,"imdb_id":"tt1234567"}):
            result=detail(1)
            self.assertEqual(result["image_status"],"ok")
            self.assertEqual(result["poster"],"https://example.com/poster.jpg")
    def test_ai_integration_mock(self):
        with patch("web.server.settings",return_value={"poster":"","ai":"test","model":"test","base":"https://example.com/v1"}),patch("web.server.ai_chat",return_value="پاسخ آزمایشی") as mock:
            result=chat(ChatRequest(messages=[Message(role="user",content="فیلم کمدی")]))
            self.assertEqual(result["mode"],"ai")
            self.assertEqual(result["answer"],"پاسخ آزمایشی")
            self.assertTrue(mock.called)
if __name__=="__main__": unittest.main()
