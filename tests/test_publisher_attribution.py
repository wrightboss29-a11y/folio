import unittest
from backend.providers import publisher_mentions_instrument

class PublisherAttribution(unittest.TestCase):
 def test_common_word_does_not_match_leveraged_fund(self):
  instrument={'symbol':'MULL','name':'GraniteShares 2x Long MU Daily ETF'}
  self.assertFalse(publisher_mentions_instrument('Cities mull data center limits','',instrument))
  self.assertFalse(publisher_mentions_instrument('CITIES MULL DATA CENTER LIMITS','',instrument))
  self.assertTrue(publisher_mentions_instrument('MULL ETF rises as shares climb','',instrument))
  self.assertTrue(publisher_mentions_instrument('Traders watch (MULL)','',instrument))
 def test_company_name_and_explicit_uppercase_ticker_match(self):
  instrument={'symbol':'NVDA','name':'NVIDIA'}
  self.assertTrue(publisher_mentions_instrument('Nvidia announces new platform','',instrument))
  self.assertTrue(publisher_mentions_instrument('Investors watch NVDA','',instrument))
  self.assertFalse(publisher_mentions_instrument('Investors watch nvda-related news','',instrument))
 def test_lowercase_company_name_can_still_match(self):
  self.assertTrue(publisher_mentions_instrument('intel announces a new chip','',{'symbol':'INTC','name':'Intel'}))
if __name__=='__main__':unittest.main()
