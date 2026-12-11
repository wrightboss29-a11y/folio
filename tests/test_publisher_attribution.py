import unittest
from backend.providers import publisher_mentions_instrument, publisher_mentioned_symbols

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
 def test_multiword_company_name_is_matched_at_word_boundaries(self):
  company={'symbol':'EXMP','name':'Example Therapeutics'}
  self.assertTrue(publisher_mentions_instrument('Example Therapeutics reports an update','',company))
  self.assertFalse(publisher_mentions_instrument('Other Example Therapeuticsplus reports an update','',company))
 def test_batch_retains_matching_and_active_instrument_rules(self):
  instruments=[{'symbol':'NVDA','name':'NVIDIA','verified':True,'status':'watching'},
               {'symbol':'MULL','name':'Micron fund','verified':True,'status':'watching'},
               {'symbol':'INTC','name':'Intel','verified':True,'status':'archived'}]
  self.assertEqual(publisher_mentioned_symbols('Nvidia and intel mull updates','',instruments),['NVDA'])
  self.assertEqual(publisher_mentioned_symbols('Nvidia and MULL ETF','',instruments),['NVDA','MULL'])
if __name__=='__main__':unittest.main()
