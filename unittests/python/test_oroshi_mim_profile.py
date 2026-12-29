#!/usr/bin/env python3
"""Generic MIM role/policy/model regression, no foundry or routing gauge needed."""
import unittest
from unittest.mock import patch
from coriolis.Hurricane import DbU, DataBase, Technology, BasicLayer

db = DataBase.getDB() or DataBase.create()
tech = Technology.create(db, 'SyntheticMim')
DbU.setPrecision(2)
DbU.setPhysicalsPerGrid(0.005, DbU.UnitPowerMicro)
from coriolis.oroshi.dtr import Rules, MimLayoutRules
from coriolis.oroshi.capacitorunit import CapacitorUnit, toDbU, toPhY

rules = Rules()
rules.load(tech)


class MimProfileTests(unittest.TestCase):
    def test_profile_and_sizing(self):
        self.assertIsNone(rules.getMimLayout())
        # Keep the original MIM and PIP sizing/perimeter convention when
        # the policy is absent (including the historical double-grid rounding).
        for name,value in [('MIMCap',2.0),('MIMPerimeterCap',0.10),
                           ('PIPCap',2.0),('PIPPerimeterCap',0.10)]:
            tech.addUnitRule(name,'synthetic test').addValue(value)
        legacy_cap = 2*3.25**2 + 4*0.10*3.25
        rect = {'width':toDbU(3.0),'height':toDbU(4.0)}
        with patch.object(CapacitorUnit,'rules',rules):
            for cap_type in ('MIMCap','PIPCap'):
                unit = CapacitorUnit(None,cap_type,[0,0],capacitance=legacy_cap)
                self.assertAlmostEqual(toPhY(unit.capDim['width']),3.26)
                self.assertAlmostEqual(unit.__computeCapacitance__(rect,cap_type),
                                       2*3*4 + 0.10*(3+4))
                self.assertFalse(unit._sameCapValue(1.0,1.0 + 1e-10))
        tech.addUnitRule('MIMLayoutProfile','test').addValue(1.0)
        with self.assertRaisesRegex(ValueError,'Missing MIM layer role'):
            rules.getMimLayout()
        # Deliberately use arbitrary layer names and distinct via layers.
        for i,alias in enumerate(MimLayoutRules.aliases.values()):
            name = 'layer{}'.format(i)
            BasicLayer.create(tech,name,BasicLayer.Material(BasicLayer.Material.other))
            tech.addLayerAlias(name,alias)
        p = rules.getMimLayout()
        self.assertNotEqual(p.layers['topPlateCutLayer'].getName(),
                            p.layers['bottomPlateCutLayer'].getName())
        self.assertEqual(p.layers['routingTrackLayer'].getName(),
                         p.layers['bottomPlateLayer'].getName())
        tech.addUnitRule('MIMDimensionDelta','synthetic test').addValue(0.02)
        # Exact square on the double grid; the old ceil code added 2 grids
        # and the inverse used only half the perimeter.
        w = 3.25 + 0.02
        c = 2.0*w*w + 4*0.10*w
        with patch.object(CapacitorUnit,'rules',rules):
            unit = CapacitorUnit(None,'MIMCap',[0,0],capacitance=c)
            self.assertAlmostEqual(toPhY(unit.capDim['width']),3.25)
            self.assertAlmostEqual(unit.__computeCapacitance__(unit.capDim,'MIMCap'),c)
            rect={'width':toDbU(3.0),'height':toDbU(4.0)}
            self.assertAlmostEqual(unit.__computeCapacitance__(rect,'MIMCap'),
                                   2*3.02*4.02 + 2*0.10*(3.02+4.02))
            self.assertTrue(unit._sameCapValue(1.0,1.0 + 1e-10))
            pip = CapacitorUnit(None,'PIPCap',[0,0],capacitance=legacy_cap)
            self.assertAlmostEqual(toPhY(pip.capDim['width']),3.26)
            self.assertAlmostEqual(pip.__computeCapacitance__(rect,'PIPCap'),
                                   2*3*4 + 0.10*(3+4))


if __name__ == '__main__':
    unittest.main()
