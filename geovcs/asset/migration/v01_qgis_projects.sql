CREATE TABLE IF NOT EXISTS `_qgis_projects` (
    `name` varchar(255) NOT NULL,
    `content` longblob,
    `created_user` varchar(255),
    `created_date` timestamp NULL DEFAULT NULL,
    `last_edited_user` varchar(255),
    `last_edited_date` timestamp NULL DEFAULT NULL,
    PRIMARY KEY (`name`)
);

DROP TRIGGER IF EXISTS `tr___qgis_projects__created`;
CREATE TRIGGER `tr___qgis_projects__created`
BEFORE INSERT ON `_qgis_projects`
FOR EACH ROW
SET
    NEW.`created_user` = SUBSTRING_INDEX(USER(), '@', 1),
    NEW.`created_date` = CURRENT_TIMESTAMP;

DROP TRIGGER IF EXISTS `tr___qgis_projects__updated`;
CREATE TRIGGER `tr___qgis_projects__updated`
BEFORE UPDATE ON `_qgis_projects`
FOR EACH ROW
SET
    NEW.`last_edited_user` = SUBSTRING_INDEX(USER(), '@', 1),
    NEW.`last_edited_date` = CURRENT_TIMESTAMP;
